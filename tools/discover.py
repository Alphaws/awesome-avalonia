#!/usr/bin/env python3
"""
Avalonia Project Auto-Discovery Tool

Features:
- Searches GitHub Search API for projects tagged with 'avalonia', 'avaloniaui', 'avalonia-ui' or referencing Avalonia.
- Compares with existing entries in README.md to eliminate duplicates.
- Validates repository availability and stars/metrics.
- Formats entries in accordance with copilot-instructions.md:
  `- [Name](URL) - Description.` (<100 chars, ends with period, alphabetically sorted).
- Supports --json (pure JSON to stdout, info logs to stderr) and --output <file>.
"""

import os
import re
import sys
import json
import argparse
import urllib.request
import urllib.error
import urllib.parse

README_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "README.md")

QUERY_PRESETS = [
    "topic:avalonia stars:>50",
    "topic:avaloniaui stars:>40",
    "topic:avalonia-ui stars:>40",
    "\"built with avalonia\" stars:>30",
    "\"powered by avalonia\" stars:>20"
]

def log(msg):
    sys.stderr.write(msg + "\n")
    sys.stderr.flush()

def extract_existing_urls(readme_path):
    if not os.path.exists(readme_path):
        return set()
    with open(readme_path, "r", encoding="utf-8") as f:
        content = f.read()
    # Matches [Name](url)
    urls = set(re.findall(r'\[[^\]]+\]\((https?://[^\s\)]+)\)', content))
    normalized = set()
    for u in urls:
        clean = u.strip().rstrip("/")
        normalized.add(clean.lower())
    return normalized

def search_github(query, token=None):
    headers = {
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "Awesome-Avalonia-Discovery"
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    url = f"https://api.github.com/search/repositories?q={urllib.parse.quote(query)}&sort=stars&order=desc&per_page=30"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req) as response:
            data = json.loads(response.read().decode())
            return data.get("items", [])
    except urllib.error.HTTPError as e:
        log(f"GitHub API Error for query '{query}': {e.code} - {e.reason}")
        return []
    except Exception as e:
        log(f"Error querying GitHub for '{query}': {e}")
        return []

def format_description(desc):
    if not desc:
        desc = "Cross-platform application built with Avalonia."
    desc = desc.strip()
    if not desc.endswith("."):
        desc += "."
    # Ensure length under 100 chars
    if len(desc) > 95:
        desc = desc[:92].rstrip() + "..."
        if not desc.endswith("."):
            desc += "."
    return desc

def discover_projects(token=None, min_stars=30):
    existing_urls = extract_existing_urls(README_PATH)
    log(f"Found {len(existing_urls)} existing repository links in README.md")

    discovered = {}
    for query in QUERY_PRESETS:
        log(f"Searching GitHub: {query}...")
        items = search_github(query, token)
        for item in items:
            repo_url = item.get("html_url", "").strip().rstrip("/")
            if not repo_url or repo_url.lower() in existing_urls:
                continue

            stars = item.get("stargazers_count", 0)
            if stars < min_stars:
                continue

            full_name = item.get("full_name", "")
            if "awesome-avalonia" in full_name.lower() or full_name.lower() == "avaloniaui/avalonia":
                continue

            name = item.get("name", "")
            raw_desc = item.get("description", "")
            description = format_description(raw_desc)

            if repo_url.lower() not in discovered:
                discovered[repo_url.lower()] = {
                    "name": name,
                    "url": repo_url,
                    "stars": stars,
                    "description": description,
                    "language": item.get("language", "C#"),
                    "topics": item.get("topics", [])
                }

    results = list(discovered.values())
    results.sort(key=lambda x: x["name"].lower())
    return results

def main():
    parser = argparse.ArgumentParser(description="Discover new Avalonia projects on GitHub")
    parser.add_argument("--token", default=os.environ.get("GITHUB_TOKEN"), help="GitHub Personal Access Token")
    parser.add_argument("--min-stars", type=int, default=30, help="Minimum stars filter")
    parser.add_argument("--json", action="store_true", help="Output results as JSON")
    parser.add_argument("--output", help="Write JSON results to a specific file")
    parser.add_argument("--append", action="store_true", help="Append new entries to README.md under an Inbox section")
    args = parser.parse_args()

    results = discover_projects(token=args.token, min_stars=args.min_stars)
    log(f"\nDiscovered {len(results)} new candidate projects.\n")

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)
        log(f"Wrote JSON to {args.output}")

    if args.json:
        print(json.dumps(results, indent=2))
        return

    formatted_lines = []
    for p in results:
        line = f"- [{p['name']}]({p['url']}) - {p['description']} (⭐ {p['stars']})"
        formatted_lines.append(line)
        print(line)

    if args.append and formatted_lines:
        inbox_header = "\n\n### Discovered Candidates (Auto-Review)\n\n"
        with open(README_PATH, "a", encoding="utf-8") as f:
            f.write(inbox_header)
            f.write("\n".join(formatted_lines) + "\n")
        log(f"Successfully appended {len(formatted_lines)} candidates to README.md")

if __name__ == "__main__":
    main()
