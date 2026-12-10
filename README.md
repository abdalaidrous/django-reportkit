# django-reportkit

Django reports on top of [pyreportkit](https://pypi.org/project/pyreportkit/): declare a report over a queryset, and
get a paginated HTML preview with filters, and downloads in PDF, Excel and Word that never block the request on large
data: small exports stream from a temporary file, large ones run in the background with a status page.

The data and the totals come from your database (the totals are aggregated over every filtered row, not one page);
pyreportkit only lays them out.

## Installation

```bash
pip install django-reportkit             # HTML preview and exports
pip install "django-reportkit[all]"      # + PDF, Excel, Word, Celery and Django REST Framework
pip install "django-reportkit[rest]"     # only the REST API
```

```python
INSTALLED_APPS = [..., "django_reportkit"]
```

```bash
python manage.py migrate django_reportkit
```

Requires Python 3.10+ and Django 4.2+.

## A report

```python
from django import forms
from django_reportkit import Column, ModelReport, Sum


class MovementFilterForm(forms.Form):
    date_from = forms.DateField(required=False)
    account = forms.CharField(required=False)


class MovementReport(ModelReport):
    title = "تقرير الحركة المالية"
    model = Movement
    filter_form = MovementFilterForm
    filter_lookups = {"date_from": "date__gte", "account": "account__name"}
    formats = ("pdf", "xlsx", "xlsx-data", "docx", "csv")
    paginate_by = 50
    permission_required = "ledger.view_movement"
    columns = (
        Column("voucher", "رقم السند", align="center"),
        Column("date", "التاريخ", format="date", date_format="%d/%m/%Y"),
        Column("account__name", "الحساب"),
        Column("amount", "المبلغ", format="currency", currency="﷼"),
    )
    totals = {"amount": Sum("amount")}

    def get_queryset(self):
        return super().get_queryset().filter(company=self.user.company).order_by("date")

    def build(self, builder, table):                      # optional: anything ReportBuilder offers
        return builder.header(hotel_identity(), repeat=True).add(table).qr_code(self.verification_url()).page_number()
```

```python
# urls.py
urlpatterns = [
    path("reports/movements/", include(MovementReport.urls())),   # preview and exports
    path("reports/", include("django_reportkit.urls")),           # background job status and downloads
]
```

| URL | Name | What it does |
|---|---|---|
| `reports/movements/` | `movement-report-preview` | One page of rows (`?page=`), the filter form and download links; totals of every row. |
| `reports/movements/export/<format>/` | `movement-report-export` | Downloads the filtered report, or starts a background job when it is large. |
| `reports/jobs/<id>/` | `django_reportkit:job` | The job's progress (`?format=json` for polling) and its download link. |
| `reports/jobs/<id>/download/` | `django_reportkit:download` | The stored file, for the job's user. |

Reports require a logged-in user: anonymous visitors are sent to `LOGIN_URL`. Set `login_required = False` for a
public report; its background exports still ask for a login, since a job belongs to the user who started it and only
that user (or staff) can follow and download it. `permission_required` adds Django permissions on top.

Columns read `values()` fields, so related fields (`account__name`) and annotations work, and rows stream with
`iterator()`. Columns take every pyreportkit `TableColumn` option. `Report` (without a model) is the base class for
reports whose rows come from somewhere else: implement `get_rows()`, `count()`, `get_page()` and optionally
`get_totals()`.

## REST API (Django REST Framework)

Register the reports once and include one set of URLs that serves all of them by slug (for a generic report
viewer):

```python
# ledger/reports.py (every installed app's reports.py is imported at startup)
from django_reportkit import ModelReport, register

@register
class MovementReport(ModelReport):          # slug "movement-report"; set slug = "..." to choose it
    ...

# urls.py
urlpatterns = [path("api/reports/", include("django_reportkit.rest.urls"))]
```

| Request | Response |
|---|---|
| `GET api/reports/` | The registered reports the user may open: `[{"slug", "title", "formats", "preview_url", "html_url"}]`. |
| `GET api/reports/<slug>/?page=2&...` | JSON page (below). |
| `GET api/reports/<slug>/html/?page=2&...` | One page as a complete HTML document laid out like the PDF; `X-Report-Page`, `X-Report-Pages` and `X-Report-Count` headers (list them in `CORS_EXPOSE_HEADERS` for another origin). |
| `GET api/reports/<slug>/export/<format>/?...` | The file, or `202` with a background job. |

A single report can also get its own URLs: `path("api/movements/", include(MovementReport.api_urls()))`.

Authentication is whatever `REST_FRAMEWORK` configures (session, token, JWT...); the report's `login_required` and
`permission_required` still apply. `api_urls(authentication_classes=[...], throttle_classes=[...])` passes options to
the views.

| Request | Response |
|---|---|
| `GET api/reports/movement-report/?page=2&date_from=2026-11-01` | `{"count", "page", "pages", "next", "previous", "columns", "results", "totals", "filters", "downloads"}`; totals cover every filtered row. Invalid filters: `400 {"detail", "code": "report_filter", "errors": {...}}`. |
| `GET api/reports/movement-report/export/xlsx/?...` | The file for a small report; `202 Accepted` with the job (and `Location: status_url`) for a large one; `413` with `"code": "export_too_large"` above `MAX_ROWS`. |
| `GET api/reports/jobs/<id>/` | `{"id", "status", "label", "finished", "error", "rows", "status_url", "download_url", ...}`: poll until `finished`. |
| `GET api/reports/jobs/<id>/download/` | The stored file, for the job's user. |

Every error is JSON with a friendly `detail` and a stable `code`; the traceback only goes to the logs.

### Pagination and ViewSets

The URLs are served by two ViewSets, `django_reportkit.rest.views.ReportViewSet` (list, retrieve, `html`,
`export/<format>`) and `ReportJobViewSet` (retrieve, `download`). A page goes through DRF's pagination class
(`DEFAULT_PAGINATION_CLASS`, or `pagination_class` on a subclass or in `api_urls(pagination_class=...)`), so the
JSON page and the HTML page follow the project's own format and query parameters; the report adds `title`,
`columns`, `totals`, `filters` and `downloads` to the paginated response, and the pagination parameters never reach
the filters. Without a pagination class the API uses `?page=` and `?page_size=` and the format above.

The ViewSets can also be registered in the project's own router; keep `django_reportkit.rest.urls` included as
well, since the export and job links point at its URL names:

```python
router.register("reports/jobs", ReportJobViewSet, basename="report-job")
router.register("reports", ReportViewSet, basename="report")
```

## Reports scoped by the request

When a report depends on request state, such as a tenant or property selected by a header, resolve it once from the
request and keep it in the report's parameters, so background jobs rebuild the same report:

```python
@register
class PropertyMovementReport(ModelReport):
    @classmethod
    def has_request_permission(cls, request):            # who may open the report
        return request.user.is_authenticated and request.property is not None

    @classmethod
    def request_context(cls, request):                    # JSON-ready, stored with background jobs
        return {"property_id": str(request.property.pk)}

    def get_queryset(self):
        return Movement.objects.filter(property_id=self.params.context["property_id"])

    def prepare_row(self, row):                           # stored codes -> labels, for every row
        return {**row, "direction": DIRECTIONS[row["direction"]]}
```

Raise `PermissionDenied` or `Http404` from `request_context` to refuse a request.

## How exports are delivered

`ExportPolicy` decides from the row count:

- up to `DIRECT_LIMITS[format]`: written to a temporary file and streamed with `FileResponse`;
- up to `MAX_ROWS[format]`: a `ReportJob` runs in the background, the user goes to its status page, and the file is kept
  in storage for `JOB_TTL_HOURS`;
- above it: a friendly refusal that suggests "Excel (data)" (streamed, no row limit) or narrower filters.

Errors are logged with their traceback; users see a short message (filters, size, unavailable format, or a generic
failure), never a server error page.

## Export options per report

Each format starts from its own pyreportkit options ("Excel (data)" is `mode="data", streaming=True`; PDF uses the
`PDF_WORKERS` setting), and a report can add its own on top. "Excel (data)" sheets have an AutoFilter and a frozen
header row by default (the formatted "xlsx" layout has neither). Turn them off for every report in settings
(`SHOW_FILTERS` is described under [Hiding the filters](#hiding-the-filters)):

```python
REPORTKIT = {"SHOW_FILTERS": False, "EXCEL_FREEZE_HEADER": False}
```

or for one report on its class, which wins over the settings (the default `None` follows them):

```python
class MovementReport(ModelReport):
    excel_auto_filter = False      # no AutoFilter on the header row
    excel_freeze_header = False    # the header row scrolls with the data
```

CSV writes the report table (header, rows, then the totals row) with plain machine-readable values in UTF-8 with a BOM,
so Excel opens Arabic text correctly; it is offered by default and has no row limit.

For any other option, override `export_options(format_name)` and return
[`ExcelOptions`](https://pypi.org/project/pyreportkit/), `PdfOptions` or `CsvOptions` (for example
`{"delimiter": ";", "include_footer": False}`) fields; they are merged over the format's
defaults. pyreportkit validates the result, so an invalid combination (for example `streaming=True` for the formatted
"xlsx") raises instead of being corrected. Word and HTML exports take no options.

```python
    def export_options(self, format_name):
        options = super().export_options(format_name)
        if format_name == "xlsx-data":
            options["sheet_name"] = "Movements"
        return options
```

The same options apply to direct downloads and background jobs. While a document is built for a download,
`self.export_format` names the format (`"pdf"`, `"xlsx-data"`, ...); it is `None` for the preview and HTML pages, so a
report can lay out differently per format:

```python
    def build(self, builder, table):
        if self.export_format == "xlsx-data":         # a plain data sheet
            return builder.add(table)
        return builder.header(company_identity(), repeat=True).add(table).page_number()
```

## Hiding the filters

One setting hides the filters in every format for every report:

```python
REPORTKIT = {"SHOW_FILTERS": False}
```

The preview page then has no filter form, and "Excel (data)" sheets have no AutoFilter. HTML, PDF, Word and the
formatted "xlsx" never carry the filters, so they need nothing. The REST API reports `show_filters` (in the report
list and in each page) so a client can hide its own form. Hiding is presentation only: filter values in the query
still narrow the report. One report can choose for itself with `show_filters = True` or `False` on its class, and
`excel_auto_filter` still wins for its Excel sheets.

## Settings

```python
REPORTKIT = {
    "PAGINATE_BY": 50,
    "MAX_PAGE_SIZE": 100,                                             # the largest ?page_size=
    "DIRECT_LIMITS": {"pdf": 2000, "docx": 2000, "xlsx": 20000, "xlsx-data": 100000, "html": 5000, "csv": 100000},
    "MAX_ROWS": {"pdf": 50000, "docx": 50000, "xlsx": 100000, "xlsx-data": None, "html": 20000, "csv": None},
    "JOB_BACKEND": "django_reportkit.jobs.backends.ThreadBackend",   # or SyncBackend, CeleryBackend
    "JOB_STORAGE": "default",                                         # a key of settings.STORAGES
    "JOB_DIRECTORY": "reports",
    "JOB_TTL_HOURS": 24,
    "STATUS_POLL_SECONDS": 3,
    "PDF_WORKERS": 1,                                                 # pyreportkit parallel PDF layout
    "SHOW_FILTERS": True,                                             # filters in every format, every report
    "EXCEL_FREEZE_HEADER": True,                                      # "Excel (data)" frozen header, every report
}
```

- `ThreadBackend` (default) needs nothing else but loses a job if the process restarts; use `CeleryBackend` in
  production (`pip install "django-reportkit[celery]"`, task `django_reportkit.run_report_job`).
- Run `python manage.py cleanup_report_files` periodically to delete expired files.
- Override the templates in `django_reportkit/` (`base.html`, `preview.html`, `job.html`, `error.html`) to match your site.

## Development

Tests run with pytest-django (`tests/` has a small app and settings):

```bash
pip install -e ".[all,test]"
python -m pytest
```
