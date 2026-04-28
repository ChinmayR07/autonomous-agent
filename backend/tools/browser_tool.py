"""
Web Browser Tool — Playwright-powered autonomous browsing.
Supports: page fetch, element extraction, screenshot, click/fill actions.
"""
import asyncio
import base64
from typing import Optional
from langchain.tools import BaseTool
from pydantic import BaseModel, Field

try:
    from playwright.async_api import async_playwright, Browser, Page
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False


class BrowserInput(BaseModel):
    url: str = Field(description="URL to navigate to")
    action: str = Field(
        default="read",
        description="Action: 'read' (get text), 'screenshot', 'links', 'search_google'"
    )
    query: Optional[str] = Field(
        default=None,
        description="Search query if action is 'search_google'"
    )


class WebBrowserTool(BaseTool):
    name: str = "web_browser"
    description: str = (
        "Browse websites, extract content, take screenshots, and gather information from the web. "
        "Use for: fetching page content, finding links, Google searches, reading articles. "
        "Input: url (required), action ('read'|'screenshot'|'links'|'search_google'), query (for search)."
    )
    args_schema: type[BaseModel] = BrowserInput

    def _run(self, url: str, action: str = "read", query: Optional[str] = None) -> str:
        return asyncio.run(self._arun(url, action, query))

    async def _arun(self, url: str, action: str = "read", query: Optional[str] = None) -> str:
        if not PLAYWRIGHT_AVAILABLE:
            return "❌ Playwright not installed. Run: pip install playwright && playwright install chromium"

        if action == "search_google" and query:
            url = f"https://www.google.com/search?q={query.replace(' ', '+')}"

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            try:
                context = await browser.new_context(
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Safari/537.36"
                    )
                )
                page = await context.new_page()
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_timeout(2000)

                if action == "screenshot":
                    return await self._take_screenshot(page, url)
                elif action == "links":
                    return await self._extract_links(page, url)
                elif action in ("read", "search_google"):
                    return await self._extract_text(page, url)
                else:
                    return f"Unknown action: {action}"
            finally:
                await browser.close()

    async def _extract_text(self, page: "Page", url: str) -> str:
        title = await page.title()
        # Remove nav/footer/script noise
        await page.evaluate("""
            ['nav','footer','script','style','[class*="cookie"]','[class*="banner"]']
              .forEach(s => document.querySelectorAll(s).forEach(el => el.remove()))
        """)
        text = await page.inner_text("body")
        # Trim whitespace runs
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        clean = "\n".join(lines[:300])  # max ~300 lines
        return f"📄 **{title}**\n🔗 {url}\n\n{clean}"

    async def _extract_links(self, page: "Page", url: str) -> str:
        links = await page.evaluate("""
            () => Array.from(document.querySelectorAll('a[href]'))
                .map(a => ({ text: a.innerText.trim(), href: a.href }))
                .filter(l => l.text && l.href.startsWith('http'))
                .slice(0, 30)
        """)
        result = [f"🔗 {l['text'][:80]} → {l['href']}" for l in links]
        return f"Found {len(links)} links on {url}:\n\n" + "\n".join(result)

    async def _take_screenshot(self, page: "Page", url: str) -> str:
        screenshot = await page.screenshot(full_page=False)
        b64 = base64.b64encode(screenshot).decode()
        return f"📸 Screenshot taken of {url} (base64 length: {len(b64)} chars)"
