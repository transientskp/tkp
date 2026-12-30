import os
import unittest
from tempfile import NamedTemporaryFile
from tkp.config import get_database_config
from tkp.db.dump import dump_db, dump_pg
from tkp.testutil.decorators import requires_database

class TestDump(unittest.TestCase):
    @requires_database()
    @unittest.skipUnless(get_database_config()['engine'] == "postgresql", "Postgres disabled")
    def test_database_dump_pg(self):
        dbconfig = get_database_config()
        with NamedTemporaryFile() as dumpfile:
            dump_pg(
                dbconfig['host'], dbconfig['port'], dbconfig['database'],
                dbconfig['user'], dbconfig['password'], dumpfile.name
            )

            # Output should start with "--\n-- PostgreSQL database dump\n":
            dumpfile.seek(0)
            self.assertEqual(dumpfile.readline().strip(), b"--")
            self.assertEqual(dumpfile.readline().strip(), b"-- PostgreSQL database dump")
            # And end with "-- PostgreSQL database dump complete\n--\n\n",
            # newer versions of pg_dump add a line with "\\unrestrict" to that
            dumpfile.seek(-300, os.SEEK_END)
            self.assertIn(b"-- PostgreSQL database dump complete\n--",
                          dumpfile.read())


    def test_database_dump_unknown(self):
        self.assertRaises(NotImplementedError, dump_db,
            "dummy_engine", None, None, None, None, None, None
        )
