+"""Valyu Search, web results only. https://docs.valyu.ai/api-reference/endpoint/search"""
+
+from ..search_api import Adapter, HttpRequest, _day, dedupe, env, hit, json_headers
+
+
+class Valyu(Adapter):
+    env_keys = ("VALYU_API_KEY",)
+
+    def __init__(self, result_usd: float):
+        self.result_usd = result_usd
+
+    def search_request(self, query, max_results):
+        return HttpRequest("POST", "https://api.valyu.ai/v1/search",
+                           json_headers(**{"X-API-Key": env("VALYU_API_KEY")}),
+                           {"query": query, "search_type": "web", "max_num_results": max_results})
+
+    def parse_hits(self, payload, max_results):
+        hits = []
+        for row in _results(payload):
+            if not isinstance(row, dict) or not isinstance(row.get("url"), str):
+                continue
+            entry = hit(row["url"], row.get("title"), row.get("content") or row.get("description"),
+                        {"source": row.get("source"), "publication_date": row.get("publication_date")})
+            hits.append(entry)
+        return dedupe(hits, max_results)
+
+    def search_cost(self, payload):
+        # The list price applies to returned results before URL deduplication.
+        return sum(isinstance(row, dict) for row in _results(payload)) * self.result_usd
+
+    def search(self, query, *, max_results=10, live=False, objective=None):
+        call = super().search(query, max_results=max_results, live=live, objective=objective)
+        if call.status != "ok":
+            return call
+
+        data = call.raw_response
+        if (not isinstance(data, dict) or data.get("success") is not True
+                or not isinstance(data.get("results"), list)):
+            call.error = "Valyu returned an unsuccessful or malformed search response"
+        elif data["results"] and not call.hits:
+            call.error = "Valyu returned no usable URLs in a nonempty result set"
+        elif not _web_only(data):
+            call.error = "Valyu returned unexpected sources for a web-only search"
+
+        if call.error:
+            call.status = "error"
+            call.hits, call.cost_usd = [], 0.0
+            return call
+
+        # The shared date scan can prefer a generic timestamp over Valyu's publication date.
+        for entry in call.hits:
+            if day := _day(entry["metadata"]["publication_date"]):
+                entry["published"] = day
+        return call
+
+
+def _web_only(data):
+    counts = data.get("results_by_source", {})
+    if not isinstance(counts, dict) or any(count for source, count in counts.items() if source != "web"):
+        return False
+    return all(row.get("source") in (None, "web") for row in data["results"] if isinstance(row, dict))
+
+
+def _results(payload):
+    rows = payload.get("results") if isinstance(payload, dict) else None
+    return rows if isinstance(rows, list) else []
