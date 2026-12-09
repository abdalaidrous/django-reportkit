from contextlib import contextmanager


EXCEL_FORMATS = ("xlsx", "xlsx-data")


class ReportExportMixin:
    """
    Let a report choose its pyreportkit export options per format and know which format it is being exported to.
    """

    excel_auto_filter = True
    excel_freeze_header = True
    # The name of the export format being produced ("pdf", "xlsx-data", ...), set only while exporting() runs; None for
    # previews and HTML pages.
    export_format = None

    def export_options(self, format_name):
        """
        Return the option fields for the format, merged over its defaults (ExcelOptions or PdfOptions fields); Excel
        exports follow excel_auto_filter and excel_freeze_header.
        """
        if format_name in EXCEL_FORMATS:
            return {"auto_filter": self.excel_auto_filter, "freeze_header": self.excel_freeze_header}
        return {}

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
