from tempfile import TemporaryFile

from django.utils.translation import override
from reportkit.builders import ReportExport


class ExportRunner:
    """
    Write a report in one format to a temporary file on disk, never to memory, ready to be streamed or stored.
    """

    @staticmethod
    def write(report, format, target):
        """
        Export the report to a path or a binary stream in its language, with the options it chose for the format; the
        report knows the format (export_format) while its document is built and written.
        """
        with override(report.params.language), report.exporting(format.name):
            options = format.options(report.export_options(format.name))
            ReportExport.export_to(report.document(), format.exporter, target, report.context(), **options)

    @classmethod
    def to_temporary_file(cls, report, format):
        """
        Return an open temporary file holding the export, positioned at its start; closing it deletes it.
        """
        spool = TemporaryFile()
        try:
            cls.write(report, format, spool)
        except BaseException:
            spool.close()
            raise
        spool.seek(0)
        return spool
