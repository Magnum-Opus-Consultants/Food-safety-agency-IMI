"""THE PLACE FOR THE IMPORT FROM THE HAS SYSTEM (foodsafetyaudits.co.za). NOT BUILT: FSA has no access to that system yet.

Louis, 7 Nov 2026: the HAS division keeps running its audits in the HAS system; IMI should READ the latest signed-off audit of every FSA
abattoir (audit date, final score, rating, the category scores, who audited and who verified) and not have it typed twice.

Until that is possible an audit is typed in IMI from the HAS report (has/views.py AuditNewView). Nothing about the HAS system's own interface
is known (how it is reached, what it sends, how an abattoir is named there), so nothing of it is guessed here. When access is given:
1. read the system's own description of its data, then write the reader in this module;
2. store each imported audit as a HasAudit with its own origin value (add it to the has_audit_origin check in a new migration) and the
   system's report number in source_reference, so a typed audit and the imported one for the same report can be matched;
3. typed audits stay in the history; the office page's "Where this comes from" card then says "Connected".
"""
CONNECTED = False
SOURCE = "foodsafetyaudits.co.za"


def import_latest(*args, **kwargs):
    raise NotImplementedError("The import from the HAS system is not built: FSA has no access to foodsafetyaudits.co.za yet.")
