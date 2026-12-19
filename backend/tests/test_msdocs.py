"""Microsoft support article sync: conversion, Learn URLs, indexing and retrieval (no network)."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import func, select

from app import msdocs
from app.models import GroundingSource
from app.services.rag import retrieve

ARTICLE = """---
title: Fix Contoso widget error 0xWIDGET42 in Teams
description: Explains how to fix widget error 0xWIDGET42 when users sign in to Teams.
ms.date: 03/17/2026
ms.custom:
  - sap:Teams Identity
---

# Widget error 0xWIDGET42

[!INCLUDE [Feedback](../../includes/feedback.md)]

## Symptoms

Users see error 0xWIDGET42. :::image type="content" source="media/x.png" alt-text="Screenshot.":::

> [!NOTE]
> Only affects desktop.

## Resolution

1. Run `Reset-WidgetCache -All`.
1. See [sign-in loop](../teams-sign-in/sign-in-loop.md#cause) and [admin center](/microsoft-365/admin).

![diagram](media/diagram.png)
<!-- internal comment -->
"""


def test_learn_urls_per_docset():
    assert msdocs.learn_url("Teams/teams-sign-in/sign-in-loop.md") == (
        "https://learn.microsoft.com/en-us/troubleshoot/microsoftteams/teams-sign-in/sign-in-loop"
    )
    assert msdocs.learn_url("Exchange/ExchangeOnline/email-delivery/ndr/x.md") == (
        "https://learn.microsoft.com/en-us/troubleshoot/exchange/email-delivery/ndr/x"
    )
    assert msdocs.learn_url("support/entra/entra-id/mfa/y.md") == (
        "https://learn.microsoft.com/en-us/troubleshoot/entra/entra-id/mfa/y"
    )
    assert msdocs.learn_url("SharePoint/SharePointOnline/administration/z.md") == (
        "https://learn.microsoft.com/en-us/troubleshoot/sharepoint/administration/z"
    )
    assert msdocs.learn_url("Unknown/a.md") is None


def test_convert_article_cleans_markup_and_stamps_version():
    a = msdocs.convert_article(ARTICLE, "Teams/widgets/widget-error.md", product="Teams", version="abcdef123456789")
    assert a is not None
    assert a.meta["title"] == "Fix Contoso widget error 0xWIDGET42 in Teams"
    assert a.meta["version"] == "03/17/2026@abcdef1234"
    assert a.meta["license"] == "CC-BY-4.0"
    assert a.meta["url"].endswith("/troubleshoot/microsoftteams/widgets/widget-error")
    sections = dict(a.sections)
    assert set(sections) == {"Overview", "Symptoms", "Resolution"}
    text = "\n".join(sections.values())
    for junk in ("[!INCLUDE", ":::image", "![diagram]", "<!--", "[!NOTE]"):
        assert junk not in text
    assert "**Note:**" in sections["Symptoms"]
    assert "(https://learn.microsoft.com/en-us/troubleshoot/microsoftteams/teams-sign-in/sign-in-loop#cause)" in text
    assert "(https://learn.microsoft.com/en-us/microsoft-365/admin)" in text


def test_redirects_and_long_sections():
    assert msdocs.convert_article("---\nredirect_url: /x\n---\n# t\n", "Teams/a.md", product="Teams",
                                  version="v") is None
    long_body = "---\ntitle: T\n---\n## Resolution\n\n" + "\n\n".join(f"Paragraph {i} " + "x" * 300
                                                                       for i in range(20))
    a = msdocs.convert_article(long_body, "Teams/a.md", product="Teams", version="v")
    assert a is not None
    assert len(a.sections) > 1
    assert all(len(c) <= msdocs.MAX_CHUNK_CHARS for _, c in a.sections)
    assert a.sections[1][0] == "Resolution (part 2)"


def _tree(tmp_path: Path) -> Path:
    folder = tmp_path / "Teams" / "widgets"
    folder.mkdir(parents=True)
    (folder / "widget-error.md").write_text(ARTICLE, encoding="utf-8")
    (folder / "toc.md").write_text("# toc", encoding="utf-8")
    (tmp_path / "Teams" / "includes").mkdir()
    (tmp_path / "Teams" / "includes" / "feedback.md").write_text("feedback", encoding="utf-8")
    return tmp_path


def _demo_sources(session) -> int:  # type: ignore[no-untyped-def]
    return int(session.scalar(select(func.count(GroundingSource.id)).where(
        GroundingSource.tenant_id.is_(None), GroundingSource.version_stamp.like("demo-snapshot%"))) or 0)


def test_sync_indexes_retrieves_and_replaces(session, seeded, tmp_path):
    root = _tree(tmp_path)
    area = msdocs.PRODUCT_AREAS["teams"]
    demo_before = _demo_sources(session)
    tenant = seeded["tenants"]["fabrikam"]

    first = msdocs.sync(session, root, [area], version="1111111111aa")
    assert first["articles"] == 1 and first["removed"] == 0
    hits = retrieve(session, "Teams error 0xWIDGET42 Reset-WidgetCache", tenant_id=tenant, product="Teams")
    assert hits and hits[0].title.startswith("Fix Contoso widget error")
    assert hits[0].url and hits[0].url.startswith("https://learn.microsoft.com/")
    assert hits[0].version_stamp.endswith("@1111111111")

    second = msdocs.sync(session, root, [area], version="2222222222bb")
    assert second["removed"] == 1 and second["articles"] == 1
    assert _demo_sources(session) == demo_before  # the bundled demo corpus is never removed
    hits = retrieve(session, "Teams error 0xWIDGET42 Reset-WidgetCache", tenant_id=tenant, product="Teams")
    assert hits[0].version_stamp.endswith("@2222222222")  # retrieval cache saw the re-index
    assert msdocs.status(session) == [("Teams", 1, "03/17/2026@2222222222")]

    assert msdocs.remove_indexed(session) == 1
    hits = retrieve(session, "Teams error 0xWIDGET42 Reset-WidgetCache", tenant_id=tenant, product="Teams")
    assert not any("0xWIDGET42" in h.content for h in hits)
