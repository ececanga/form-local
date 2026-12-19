# Jobbnorge adapter

Jobbnorge is one domain adapter within FormLocal. It retains the editor behavior
observed in a real PhD application. It is not evidence that arbitrary recruitment
platforms have the same workflows.

```sh
formlocal browser --url 'https://jobseeker.jobbnorge.no/client/apply/123456/cv'
formlocal extract '/path/to/CV.pdf' '/path/to/motivation-letter.docx'
formlocal review personal.first_name Alex --note 'Confirmed by applicant'
formlocal review education.0.start_date 2022-09 --note 'Applicant confirmed September 2022'
formlocal cv --page-url 'https://jobseeker.jobbnorge.no/client/apply/123456/cv'
formlocal cv --page-url 'https://jobseeker.jobbnorge.no/client/apply/123456/cv' --sections education employment --apply
```

Confirm every needed field. Common CV extraction produces domain-specific
`personal`, `education`, `employment`, `languages`, `certifications`, `references`
and `application` sections, alongside optional generic `data`. A scheduled exam
is not an awarded certification. Unknown dates and language levels remain unresolved.

The CV command supports education, employment, languages, certifications, references
and commissions. A local journal binds source fingerprints to saved section snapshots.
Existing cards without a journal require manual reconciliation. Keep `cv_progress.json`
with the profile. Source changes or changes to a saved section stop automatic additions.

Custom month selectors are checked against the bound application value and persisted
summary. A widget's changed display alone is insufficient. Closed month/year periods
are currently required by the dedicated adapter; ongoing roles need inspection of the
site's current-role controls and manual handling. Other locales/site versions may need updates.

Use `formlocal inspect` and `fill` for other steps. Keep a separate mapping per exact
URL using `--mapping .local-data/personal-mapping.json`. File upload, navigation between
steps, personal declarations and final submission remain manual. Chrome stays open.

Varbi, ReachMee and Workday have no dedicated adapters yet.
