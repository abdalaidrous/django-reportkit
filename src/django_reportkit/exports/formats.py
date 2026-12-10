from dataclasses import dataclass

from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext_lazy as _

from ..conf import reportkit_settings
from ..errors.exceptions import UnknownFormatError

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@dataclass(frozen=True)
class ExportFormat:
    """
    One downloadable format: the pyreportkit exporter it uses, the file it produces and how to export large reports.
    """

    name: str
    exporter: str
    extension: str
    content_type: str
    label: str

    def options(self, overrides=None):
        """
        Return the pyreportkit export options: this format's defaults with the report's overrides on top. The options
        class validates the result, so an invalid combination (a streaming formatted workbook) raises instead of being
        silently corrected.
        """
        fields = {**self.default_options(), **(overrides or {})}
        options_class = self.options_class()

        if options_class is None:
            if fields:
                raise ImproperlyConfigured(f"The {self.name!r} export takes no options, got {', '.join(sorted(fields))}.")
            return {}

        return {"options": options_class(**fields)}

    def default_options(self):
        """
        Return the option fields this format needs, before the report's own.
        """
        if self.name == "pdf":
            return {"workers": reportkit_settings.PDF_WORKERS}
        if self.name == "xlsx-data":
            return {"mode": "data", "streaming": True}
        return {}

    def options_class(self):
        """
        Return the pyreportkit options class of this format's exporter, or None when it takes no options; imported
        lazily so missing optional exporters fail only when used.
        """
        if self.exporter == "pdf":
            from reportkit.exporters.pdf import PdfOptions

            return PdfOptions
        if self.exporter == "xlsx":
            from reportkit.exporters.excel import ExcelOptions

            return ExcelOptions
        if self.exporter == "csv":
            from reportkit.exporters.csv import CsvOptions

            return CsvOptions
        return None

    def filename(self, slug):
        """
        Return the download file name.
        """
        return f"{slug}.{self.extension}"


FORMATS = {
    "pdf": ExportFormat("pdf", "pdf", "pdf", "application/pdf", _("PDF")),
    "xlsx": ExportFormat("xlsx", "xlsx", "xlsx", XLSX, _("Excel")),
    "xlsx-data": ExportFormat("xlsx-data", "xlsx", "xlsx", XLSX, _("Excel (data)")),
    "docx": ExportFormat("docx", "docx", "docx", DOCX, _("Word")),
    "html": ExportFormat("html", "html", "html", "text/html; charset=utf-8", _("HTML")),
    "csv": ExportFormat("csv", "csv", "csv", "text/csv; charset=utf-8", _("CSV")),
}


def get_format(report, name):
    """
    Return the export format when the report offers it.
    """
    if name not in report.formats or name not in FORMATS:
        raise UnknownFormatError(name)
    return FORMATS[name]
