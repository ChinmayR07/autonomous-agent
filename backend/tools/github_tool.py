"""
GitHub Tool — interact with GitHub's REST API.
Supports: search repos, get repo info, read files, list issues, trending repos.
Works without a token (rate-limited) or with GITHUB_TOKEN for higher limits.
"""
import os
import json
from typing import Optional
import httpx
from langchain.tools import BaseTool
from pydantic import BaseModel, Field


class GitHubInput(BaseModel):
    action: str = Field(
        description=(
            "Action to perform. One of: "
            "'search_repos' (find repos by query), "
            "'get_repo' (repo info + stats), "
            "'read_file' (read a file from a repo), "
            "'list_issues' (open issues for a repo), "
            "'trending' (trending repos today)"
        )
    )
    query: Optional[str] = Field(
        default=None,
        description="Search query for search_repos, or 'owner/repo' for get_repo/read_file/list_issues"
    )
    path: Optional[str] = Field(
        default=None,
        description="File path within repo for read_file action (e.g. 'README.md')"
    )
    language: Optional[str] = Field(
        default=None,
        description="Filter by language for search_repos or trending (e.g. 'python')"
    )


class GitHubTool(BaseTool):
    name: str = "github"
    description: str = (
        "Interact with GitHub. Actions: "
        "'search_repos' — search for repositories by keyword; "
        "'get_repo' — get stats (stars, forks, description) for owner/repo; "
        "'read_file' — read a file's content from a repo; "
        "'list_issues' — list open issues for a repo; "
        "'trending' — get today's trending repositories. "
        "No auth needed for public data. Use query='owner/repo' format for specific repos."
    )
    args_schema: type[BaseModel] = GitHubInput

    def _headers(self) -> dict:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        token = os.getenv("GITHUB_TOKEN", "").strip()
        if token and not token.startswith(("ghp_your_", "github_pat_your_", "your_")):
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def _get(self, url: str, params: dict = None) -> dict:
        with httpx.Client(timeout=15) as client:
            r = client.get(url, headers=self._headers(), params=params)
            r.raise_for_status()
            return r.json()

    def _run(
        self,
        action: str,
        query: Optional[str] = None,
        path: Optional[str] = None,
        language: Optional[str] = None,
    ) -> str:
        try:
            if action == "search_repos":
                return self._search_repos(query, language)
            elif action == "get_repo":
                return self._get_repo(query)
            elif action == "read_file":
                return self._read_file(query, path)
            elif action == "list_issues":
                return self._list_issues(query)
            elif action == "trending":
                return self._trending(language)
            else:
                return f"❌ Unknown action: {action}. Use search_repos, get_repo, read_file, list_issues, or trending."
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 403:
                return "❌ GitHub rate limit hit. Set GITHUB_TOKEN env var for higher limits."
            elif e.response.status_code == 404:
                return f"❌ Not found: {query}"
            return f"❌ GitHub API error: {e}"
        except Exception as e:
            return f"❌ Error: {e}"

    async def _arun(self, action: str, query: Optional[str] = None,
                    path: Optional[str] = None, language: Optional[str] = None) -> str:
        return self._run(action, query, path, language)

    def _search_repos(self, query: str, language: Optional[str] = None) -> str:
        q = query or ""
        if language:
            q += f" language:{language}"
        data = self._get("https://api.github.com/search/repositories", {
            "q": q, "sort": "stars", "order": "desc", "per_page": 8
        })
        items = data.get("items", [])
        total = data.get("total_count", 0)
        if not items:
            return f"No repositories found for: {query}"

        lines = [f"🔍 Found {total:,} repos for **{query}** (top {len(items)}):\n"]
        for r in items:
            lang = r.get("language") or "—"
            lines.append(
                f"**{r['full_name']}** ⭐ {r['stargazers_count']:,} | 🍴 {r['forks_count']:,} | {lang}\n"
                f"  {r.get('description') or 'No description'}\n"
                f"  🔗 {r['html_url']}\n"
            )
        return "\n".join(lines)

    def _get_repo(self, repo: str) -> str:
        if not repo or "/" not in repo:
            return "❌ Provide repo as 'owner/repo' (e.g. 'openai/openai-python')"
        data = self._get(f"https://api.github.com/repos/{repo}")

        # Also get recent commit activity
        try:
            commits = self._get(f"https://api.github.com/repos/{repo}/commits", {"per_page": 3})
            recent = [f"  - {c['commit']['message'].splitlines()[0][:80]} ({c['commit']['author']['date'][:10]})" for c in commits]
            commit_str = "\n".join(recent)
        except Exception:
            commit_str = "  (unavailable)"

        topics = ", ".join(data.get("topics", [])) or "none"
        return (
            f"## {data['full_name']}\n\n"
            f"**Description:** {data.get('description') or 'N/A'}\n"
            f"**Language:** {data.get('language') or 'N/A'} | "
            f"**Stars:** ⭐ {data['stargazers_count']:,} | "
            f"**Forks:** 🍴 {data['forks_count']:,} | "
            f"**Open Issues:** {data['open_issues_count']:,}\n"
            f"**License:** {(data.get('license') or {}).get('name', 'N/A')}\n"
            f"**Topics:** {topics}\n"
            f"**Created:** {data['created_at'][:10]} | **Updated:** {data['updated_at'][:10]}\n"
            f"**URL:** {data['html_url']}\n\n"
            f"**Recent commits:**\n{commit_str}"
        )

    def _read_file(self, repo: str, path: str) -> str:
        if not repo or "/" not in repo:
            return "❌ Provide repo as 'owner/repo'"
        if not path:
            return "❌ Provide file path (e.g. 'README.md')"

        import base64
        data = self._get(f"https://api.github.com/repos/{repo}/contents/{path}")
        if data.get("type") != "file":
            return f"❌ {path} is not a file (it's a {data.get('type')})"

        size = data.get("size", 0)
        if size > 100_000:
            return f"❌ File too large ({size:,} bytes). Try a smaller file."

        content = base64.b64decode(data["content"]).decode("utf-8", errors="replace")
        if len(content) > 6000:
            content = content[:6000] + "\n\n[...truncated]"

        return f"📄 **{repo}/{path}** ({size:,} bytes)\n\n```\n{content}\n```"

    def _list_issues(self, repo: str) -> str:
        if not repo or "/" not in repo:
            return "❌ Provide repo as 'owner/repo'"
        issues = self._get(
            f"https://api.github.com/repos/{repo}/issues",
            {"state": "open", "per_page": 10, "sort": "updated"}
        )
        if not issues:
            return f"✅ No open issues for {repo}"

        lines = [f"🐛 **Open issues in {repo}** ({len(issues)} shown):\n"]
        for issue in issues:
            if "pull_request" in issue:
                continue  # skip PRs
            labels = ", ".join(l["name"] for l in issue.get("labels", [])) or "none"
            lines.append(
                f"**#{issue['number']}** {issue['title']}\n"
                f"  Labels: {labels} | Updated: {issue['updated_at'][:10]}\n"
                f"  {issue['html_url']}\n"
            )
        return "\n".join(lines)

    def _trending(self, language: Optional[str] = None) -> str:
        # GitHub doesn't have an official trending API, so we search
        # for recently-created popular repos as a proxy
        q = "stars:>50 created:>2024-01-01"
        if language:
            q += f" language:{language}"
        data = self._get("https://api.github.com/search/repositories", {
            "q": q, "sort": "stars", "order": "desc", "per_page": 8
        })
        items = data.get("items", [])
        lang_str = f" ({language})" if language else ""
        lines = [f"🔥 **Trending GitHub Repos{lang_str}**\n"]
        for r in items:
            lang = r.get("language") or "—"
            lines.append(
                f"**{r['full_name']}** ⭐ {r['stargazers_count']:,}\n"
                f"  {r.get('description') or 'No description'}\n"
                f"  Language: {lang} | {r['html_url']}\n"
            )
        return "\n".join(lines)
