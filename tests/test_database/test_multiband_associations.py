"""
Tests for the multi-band cases in "Source Association Logic" in the
documentation (documentation/devref/database/assoc.rst).
"""
import unittest
from collections import defaultdict

import tkp.db
from tkp.db import general as dbgen
from tkp.db.associations import associate_extracted_sources
from tkp.testutil import db_subs
from tkp.testutil.decorators import requires_database

RA, DEC = 123., 10.
BANDS = 140e6, 180e6


class TestMultiBandAssociations(unittest.TestCase):
    @requires_database()
    def setUp(self):
        self.dataset = tkp.db.DataSet(data={'description': "multi-band assoc"})

    def tearDown(self):
        tkp.db.rollback()

    def process(self, epochs):
        """
        Store and associate sources.

        args:
            epochs (list): for each epoch and each band, a dict that maps the
                flux to the offset in declination in arcseconds. The fluxes
                are unique, so the tests can recognise the sources.
        """
        times = [im['taustart_ts'] for im in
                 db_subs.generate_timespaced_dbimages_data(len(epochs))]
        for time, bands in zip(times, epochs):
            for freq, sources in zip(BANDS, bands):
                image = tkp.db.Image(
                    dataset=self.dataset,
                    data=db_subs.example_dbimage_data_dict(taustart_ts=time,
                                                           freq_eff=freq))
                dbgen.insert_extracted_sources(image.id, [
                    db_subs.example_extractedsource_tuple(
                        ra=RA, dec=DEC + offset / 3600., flux=flux, peak=flux)
                    for flux, offset in sources.items()], 'blind')
                associate_extracted_sources(image.id, deRuiter_r=3.717)

    def lightcurves(self):
        """
        returns:
            list: for each entry of the running catalog a tuple with, for each
                band, the sorted fluxes
        """
        rows = tkp.db.execute("""\
        SELECT a.runcat, b.freq_central, x.f_int
          FROM assocxtrsource a
               JOIN runningcatalog r ON a.runcat = r.id
               JOIN extractedsource x ON a.xtrsrc = x.id
               JOIN image i ON x.image = i.id
               JOIN frequencyband b ON i.band = b.id
         WHERE r.dataset = %(dataset)s
        """, {'dataset': self.dataset.id}).fetchall()
        result = defaultdict(lambda: ([], []))
        for runcat, freq, flux in rows:
            result[runcat][BANDS.index(freq)].append(flux)
        self.check_averages(result)
        return sorted(tuple(sorted(band) for band in bands)
                      for bands in result.values())

    def check_averages(self, lightcurves):
        """Is the average flux kept per band?"""
        rows = tkp.db.execute("""\
        SELECT f.runcat, b.freq_central, f.f_datapoints, f.avg_f_int
          FROM runningcatalog_flux f
               JOIN runningcatalog r ON f.runcat = r.id
               JOIN frequencyband b ON f.band = b.id
         WHERE r.dataset = %(dataset)s
        """, {'dataset': self.dataset.id}).fetchall()
        self.assertEqual(len(rows), sum(1 for bands in lightcurves.values()
                                        for band in bands if band))
        for runcat, freq, datapoints, average in rows:
            fluxes = lightcurves[runcat][BANDS.index(freq)]
            self.assertEqual(datapoints, len(fluxes))
            self.assertAlmostEqual(average, sum(fluxes) / len(fluxes))

    def test_one2one(self):
        self.process([[{1: 0}, {5: 0}],
                      [{2: 0}, {6: 0}],
                      [{3: 0}, {7: 0}],
                      [{4: 0}, {8: 0}]])
        self.assertEqual(self.lightcurves(), [([1, 2, 3, 4], [5, 6, 7, 8])])

    def test_one2many(self):
        """A source splits in band 1, but not in band 2"""
        self.process([[{1: 0}, {7: 0}],
                      [{2: 0}, {8: 0}],
                      [{3: -40, 4: 40}, {9: 0}],
                      [{5: -40, 6: 40}, {10: 0}]])
        # The sources in band 2 belong to both lightcurves.
        self.assertEqual(self.lightcurves(), [([1, 2, 3, 5], [7, 8, 9, 10]),
                                              ([1, 2, 4, 6], [7, 8, 9, 10])])

    def test_many2one(self):
        """Two sources merge in band 1, but not in band 2"""
        self.process([[{1: -75, 2: 75}, {7: -75, 8: 75}],
                      [{3: -75, 4: 75}, {9: -75, 10: 75}],
                      [{5: 0}, {11: -75, 12: 75}],
                      [{6: 0}, {13: -75, 14: 75}]])
        self.assertEqual(self.lightcurves(), [([1, 3, 5, 6], [7, 9, 11, 13]),
                                              ([2, 4, 5, 6], [8, 10, 12, 14])])

    def test_many2one_crossband(self):
        """
        Two sources merge in band 2 but not in band 1, and there is a new
        source in band 2
        """
        self.process([[{1: -75, 2: 75}, {7: -75, 8: 75}],
                      [{3: -75, 4: 75}, {9: -75, 10: 75}],
                      [{5: -75, 6: 75}, {13: 0, 14: 400}]])
        self.assertEqual(self.lightcurves(), [([], [14]),
                                              ([1, 3, 5], [7, 9, 13]),
                                              ([2, 4, 6], [8, 10, 13])])
