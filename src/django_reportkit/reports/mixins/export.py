from contextlib import contextmanager

from ...conf import reportkit_settings


EXCEL_FORMATS = ("xlsx", "xlsx-data")


class ReportExportMixin:
    """
    Let a report choose its pyreportkit export options per format and know which format it is being exported to.
    """

    # None follows show_filters (and so the SHOW_FILTERS setting) and the EXCEL_FREEZE_HEADER setting.
    excel_auto_filter = None
    excel_freeze_header = None
    # The name of the export format being produced ("pdf", "xlsx-data", ...), set only while exporting() runs; None for
    # previews and HTML pages.
    export_format = None

    def export_options(self, format_name):
        """
        Return the option fields for the format, merged over its defaults (ExcelOptions or PdfOptions fields); Excel
        exports follow excel_auto_filter and excel_freeze_header, or show_filters and the EXCEL_FREEZE_HEADER setting
        when those are None.
        """
        if format_name in EXCEL_FORMATS:
            return {
                "auto_filter": self.excel_option(self.excel_auto_filter, self.filters_shown),
                "freeze_header": self.excel_option(self.excel_freeze_header, reportkit_settings.EXCEL_FREEZE_HEADER),
            }
        return {}

    @staticmethod
    def excel_option(value, default):
        """
        Return the report's own choice, or the project-wide setting when the report leaves it as None.
        """
        return default if value is None else value

    @contextmanager
    def exporting(self, format_name):
        """
        Build and write the document within this block as an export to `format_name`; the format never outlives the
        block, so a later preview starts clean.
        """
        previous, self.export_format = self.export_format, format_name

        try:
            yield self
        finally:
            self.export_format = previous
