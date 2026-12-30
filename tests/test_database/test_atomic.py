import unittest

import tkp.db
from sqlalchemy.exc import DBAPIError
from tkp.db.database import is_connection_lost
from tkp.db.model import Dataset
from tkp.testutil.decorators import requires_database


class TestAtomic(unittest.TestCase):
    @requires_database()
    def setUp(self):
        self.db = tkp.db.Database()

    def tearDown(self):
        tkp.db.rollback()

    def exists(self, *dataset_ids):
        session = self.db.Session()
        count = session.query(Dataset).filter(
            Dataset.id.in_(dataset_ids)).count()
        session.close()
        return count == len(dataset_ids)

    def insert(self):
        """Insert with a session, and update with a separate query"""
        dataset_id = tkp.db.DataSet(data={'description': 'atomic'}).id
        tkp.db.execute("UPDATE dataset SET description = 'changed' "
                       "WHERE id = %(id)s", {'id': dataset_id}, commit=True)
        return dataset_id

    def test_commit(self):
        with self.db.atomic():
            first = self.insert()
            second = self.insert()
            self.assertFalse(self.exists(first))
        self.assertTrue(self.exists(first, second))

    def test_rollback(self):
        with self.assertRaises(ZeroDivisionError):
            with self.db.atomic():
                dataset_id = self.insert()
                1 / 0
        self.assertFalse(self.exists(dataset_id))
        # and the database can still be used
        self.assertTrue(self.exists(self.insert()))

    def test_vacuum(self):
        self.db.vacuum('temprunningcatalog')
        with self.db.atomic():
            self.db.vacuum('temprunningcatalog')
            dataset_id = self.insert()
        self.assertTrue(self.exists(dataset_id))

    def test_connection_lost(self):
        with self.assertRaises(DBAPIError) as context:
            with self.db.atomic():
                dataset_id = self.insert()
                tkp.db.execute("SELECT pg_terminate_backend(pg_backend_pid())")
        self.assertTrue(is_connection_lost(context.exception))
        self.db.wait_for_connection([0])
        self.assertFalse(self.exists(dataset_id))
        self.assertTrue(self.exists(self.insert()))

    def test_invalid_query(self):
        with self.assertRaises(DBAPIError) as context:
            with self.db.atomic():
                tkp.db.execute("SELECT nonsense")
        self.assertFalse(is_connection_lost(context.exception))
