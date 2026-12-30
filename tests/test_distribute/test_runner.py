
import os
import signal
import unittest
import tkp.distribute


def kill_worker(zipped):
    if zipped[0] == 1:
        os.kill(os.getpid(), signal.SIGKILL)


def exit_worker(zipped):
    raise SystemExit(3)


def double(zipped):
    return zipped[0] * 2


def divide(zipped):
    return 1 / zipped[0]


class TestRunner(unittest.TestCase):
    def test_runner(self):
        for method in 'serial', 'multiproc':
            tkp.distribute.Runner(method)

        for method in 'serial', 'multiproc':
            runner = tkp.distribute.Runner(method)
            runner.map("get_accessors", [])

    def test_set_cores(self):
        cores = 10
        tkp.distribute.Runner('serial', cores=cores)
        multiproc_runner = tkp.distribute.Runner('multiproc', cores=cores)
        self.assertEqual(len(multiproc_runner.module.pool._processes), cores)
        tkp.distribute.Runner('multiproc')

    def test_crash(self):
        """A crash of a worker process should not lead to a hang"""
        multiproc = tkp.distribute.Runner('multiproc', cores=2).module
        for crash in kill_worker, exit_worker:
            with self.assertRaises(RuntimeError):
                multiproc.map(crash, list(range(4)), [])
            # and it should still work after that
            self.assertEqual(multiproc.map(double, [1, 2, 3], []), [2, 4, 6])

    def test_exception(self):
        """Exceptions of a task should reach the main process"""
        multiproc = tkp.distribute.Runner('multiproc', cores=2).module
        with self.assertRaises(ZeroDivisionError):
            multiproc.map(divide, [1, 0], [])

    def test_invalid_runner(self):
        self.assertRaises(NotImplementedError, tkp.distribute.Runner, 'invalid')

    def test_invalid_function(self):
        celery_runner = tkp.distribute.Runner('serial')
        self.assertRaises(NotImplementedError, celery_runner.map, "invalid",
                          list(range(5)))
