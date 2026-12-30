import unittest
from datetime import datetime
from unittest import mock

import tkp.db
import tkp.main
from sqlalchemy.exc import DBAPIError
from tkp.db.model import Image
from tkp.distribute import Runner
from tkp.steps.misc import ImageMetadataForSort
from tkp.testutil.data import fits_file
from tkp.testutil.db_subs import example_dbimage_data_dict
from tkp.testutil.decorators import requires_data, requires_database

URLS = ['image%s' % i for i in range(4)]
TIMES = [datetime(2012, 1, 1 + i) for i in range(4)]


class TestMain(unittest.TestCase):
    @requires_database()
    def setUp(self):
        self.db = tkp.db.Database()
        self.dataset = tkp.db.DataSet(data={'description': "test main"})
        self.processed = []

    def tearDown(self):
        tkp.db.rollback()

    def store(self, runner, images, *args):
        """Used instead of timestamp_step, only stores the images"""
        for url in images:
            tkp.db.Image(dataset=self.dataset, data=example_dbimage_data_dict(
                url=url, taustart_ts=TIMES[URLS.index(url)]))
            self.processed.append(url)

    def run_batch(self, step, urls=URLS):
        metadata = [ImageMetadataForSort(url=url, frequency=1e8,
                                         timestamp=TIMES[URLS.index(url)])
                    for url in urls]
        with mock.patch('tkp.main.timestamp_step', step), \
                mock.patch('tkp.main.get_metadata_for_sorting',
                           return_value=metadata), \
                mock.patch('tkp.main.RECONNECT_DELAYS', [0]):
            tkp.main.run_batch(urls, None, None, self.dataset.id, False)

    def stored(self):
        session = self.db.Session()
        urls = [row.url for row in session.query(Image.url).filter(
            Image.dataset_id == self.dataset.id)]
        session.close()
        return sorted(urls)

    def test_resume(self):
        self.run_batch(self.store, URLS[:2])
        self.run_batch(self.store, URLS)
        self.assertEqual(self.processed, URLS)
        self.assertEqual(self.stored(), URLS)

    def test_failed_timestep(self):
        def fail(runner, images, *args):
            self.store(runner, images)
            if images == [URLS[1]]:
                raise ValueError("test")
        with self.assertRaisesRegex(RuntimeError, "1 of 4 timesteps failed"):
            self.run_batch(fail)
        self.assertEqual(self.stored(), [URLS[0]] + URLS[2:])

    def test_connection_lost(self):
        lost = []

        def lose(runner, images, *args):
            self.store(runner, images)
            if images == [URLS[1]] and not lost:
                lost.append(True)
                tkp.db.execute("SELECT pg_terminate_backend(pg_backend_pid())")
        self.run_batch(lose)
        self.assertEqual(self.processed, URLS[:2] + URLS[1:])
        self.assertEqual(self.stored(), URLS)

    def test_connection_stays_lost(self):
        def lose(runner, images, *args):
            tkp.db.execute("SELECT pg_terminate_backend(pg_backend_pid())")
        error = DBAPIError("test", None, Exception("test"))
        with mock.patch.object(self.db, 'connect', side_effect=error):
            with self.assertRaises(DBAPIError):
                self.run_batch(lose)

    @requires_data(fits_file)
    def test_bad_images(self):
        for method in 'serial', 'multiproc':
            runner = Runner(method, cores=2)
            metadata = tkp.main.get_metadata_for_sorting(
                runner, ['/missing.fits', __file__, fits_file])
            self.assertEqual([m.url for m in metadata], [fits_file])
            images, accessors = tkp.main.get_accessors(
                runner, ['/missing.fits', fits_file])
            self.assertEqual(images, [fits_file])
            self.assertEqual([a.url for a in accessors], [fits_file])
            with self.assertRaises(RuntimeError):
                tkp.main.get_metadata_for_sorting(runner, ['/missing.fits'])
