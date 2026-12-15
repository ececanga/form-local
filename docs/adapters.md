# Adding a recruitment platform

The generic adapter is deliberately small. It approves exact hosts and matches
recognized accessible labels. A dedicated adapter can customize those rules and
provide an editor workflow, without changing evidence verification or write policy.

```python
from applylocal.adapters.base import SemanticAdapter


class ExampleAdapter(SemanticAdapter):
    name = "example"
    aliases = {
        **SemanticAdapter.aliases,
        "personal.first_name": ["Candidate given name"],
    }

    def __init__(self, allowed_hosts=()):
        super().__init__(["careers.example.org"])
```

Register the class in `ADAPTERS` in `applylocal/adapters/__init__.py`, then choose
`--platform example`. New adapter names are discovered by the CLI parser.
For automatic selection, update `adapter_for` with an exact URL guard.

1. Inspect a manually authenticated page. Keep the real inventory local.
2. Reproduce the relevant controls in a fictional fixture. Do not copy real page
   content, applicant details, proprietary scripts or session tokens into tests.
3. Use exact labels and roles; duplicate names need a unique group/dialog scope.
4. Order dependent fields after their parents and wait for actual options.
5. Inventory existing repeated entries. Bind additions to a reviewed summary; do
   not infer an empty history from a missing or unrecognized selector.
6. Fill each field through `Engine.fill_one` so source and overwrite checks apply.
7. Save only a scoped record editor through `Engine.click_entry_action`. Final
   application submission is outside the adapter contract.
8. Verify saved values independently of the widget display. Jobbnorge demonstrates
   why a displayed month and the application's bound month can differ.
9. Stop on source changes, unexpected navigation, ambiguity or a changed summary.

The supplied `examples/mapping.json` shows generic education repeaters. It contains
only fictional information. Real mappings are tied to an exact application URL and
must be kept in the local data directory.

Future Varbi, ReachMee and Workday adapters must be assessed against their actual
workflows. Generic label filling does not establish dedicated platform support.
