"""Small RFC 9309 matcher for capture policy, including * and $ patterns."""
import json
import re
import sys
import urllib.parse


def allowed(text: str, url: str, agent: str = "LexbenchReplay") -> bool:
    groups = []
    agents, rules = [], []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        key, sep, value = line.partition(":")
        if not sep:
            continue
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if rules:
                groups.append((agents, rules))
                agents, rules = [], []
            agents.append(value.lower())
        elif key in {"allow", "disallow"} and agents and value:
            rules.append((key, value))
    if agents:
        groups.append((agents, rules))
    specificity = max((len(a) if a != "*" else 0 for aa, _ in groups for a in aa if a == "*" or a in agent.lower()), default=-1)
    parsed = urllib.parse.urlsplit(url)
    path = urllib.parse.quote(urllib.parse.unquote(parsed.path), safe="/%:@!$&'()*+,;=-._~") or "/"
    if parsed.query:
        path += "?" + parsed.query
    matches = []
    for aa, rr in groups:
        if not any((len(a) if a != "*" else 0) == specificity and (a == "*" or a in agent.lower()) for a in aa):
            continue
        for kind, pattern in rr:
            end = pattern.endswith("$")
            source = pattern[:-1] if end else pattern
            regex = "^" + ".*".join(re.escape(p) for p in source.split("*")) + ("$" if end else "")
            if re.search(regex, path):
                matches.append((len(source.replace("*", "")), kind == "allow"))
    return max(matches)[1] if matches else True


if __name__ == "__main__":
    request = json.load(sys.stdin)
    raise SystemExit(0 if allowed(request["text"], request["url"]) else 1)
