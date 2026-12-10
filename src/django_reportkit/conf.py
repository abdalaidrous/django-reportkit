from django.conf import settings

DEFAULTS = {
    "PAGINATE_BY": 50,
    "MAX_PAGE_SIZE": 100,  # The largest ?page_size= a client may ask for.
    # Rows above which a format is generated in the background instead of during the request; None never moves it.
    "DIRECT_LIMITS": {"pdf": 2000, "docx": 2000, "xlsx": 20000, "xlsx-data": 100000, "html": 5000, "csv": 100000},
    # Rows above which a format is refused with a suggestion to use another one; None has no limit.
    "MAX_ROWS": {"pdf": 50000, "docx": 50000, "xlsx": 100000, "xlsx-data": None, "html": 20000, "csv": None},
    "JOB_BACKEND": "django_reportkit.jobs.backends.ThreadBackend",
    "JOB_STORAGE": "default",  # A key of settings.STORAGES.
    "JOB_DIRECTORY": "reports",
    "JOB_TTL_HOURS": 24,
    "STATUS_POLL_SECONDS": 3,
    "PDF_WORKERS": 1,
    # Show the filters in every format for every report: the filter form on the preview page and the AutoFilter of
    # "Excel (data)" sheets (HTML, PDF and Word documents carry no filters). A report's show_filters wins.
    "SHOW_FILTERS": True,
    # Freeze the header row of "Excel (data)" sheets for every report; a report's excel_freeze_header wins.
    "EXCEL_FREEZE_HEADER": True,
}


class ReportKitSettings:
    """
    Read settings.REPORTKIT over the defaults on every access, so overridden settings (as in tests) apply at once.
    """

    def __getattr__(self, name):
        """
        Return one setting; dictionaries are merged key by key over their defaults.
        """
        if name not in DEFAULTS:
            raise AttributeError(f"Unknown django-reportkit setting: {name}")
        configured = getattr(settings, "REPORTKIT", {}).get(name, DEFAULTS[name])
        if isinstance(DEFAULTS[name], dict):
            return {**DEFAULTS[name], **configured}
        return configured


reportkit_settings = ReportKitSettings()
