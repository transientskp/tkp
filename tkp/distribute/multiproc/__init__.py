"""
A computation distribution implementation using processes. The function that is
mapped only gets one argument, so we need to zip the iterable together with the
arguments.
"""

import atexit
import logging
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from multiprocessing import cpu_count, get_context, log_to_stderr

# use this for debugging. Will not fork processes but run everything threaded
THREADED = False

pool = None
pool_size = cpu_count()

logger = log_to_stderr()
logger.setLevel(logging.WARNING)


def _start_pool():
    global pool
    if THREADED:
        from concurrent.futures import ThreadPoolExecutor
        pool = ThreadPoolExecutor(pool_size)
        return

    logger.info("starting {} worker processes".format(pool_size))
    pool = ProcessPoolExecutor(pool_size, mp_context=get_context('fork'))
    # An executor starts its processes when they are needed. Keep all of them
    # busy for a moment, so they are all forked now. After this TraP connects
    # to the database, and that connection should not end up in the workers.
    for future in [pool.submit(time.sleep, .1) for _ in range(pool_size)]:
        future.result()


def _stop_pool():
    global pool
    if pool:
        pool.shutdown()
        pool = None


def _kill_pool():
    global pool
    if pool:
        processes = list((getattr(pool, '_processes', None) or {}).values())
        for process in processes:
            process.terminate()
        pool.shutdown(wait=False)
        pool = None


atexit.register(_stop_pool)


def set_cores(cores=0):
    """
    set the number of cores to use. 0 = autodetect
    """
    global pool_size
    _stop_pool()
    pool_size = cores or cpu_count()
    _start_pool()


def _run(func, argument):
    try:
        return func(argument)
    except SystemExit as e:
        # otherwise this would also stop the main process
        raise RuntimeError("worker process tried to exit with status "
                           "{}".format(e.code))


def map(func, iterable, args):
    if not pool:
        _start_pool()
    try:
        futures = [pool.submit(_run, func, (i, args)) for i in iterable]
        return [future.result() for future in futures]
    except BrokenProcessPool:
        # The other processes are stopped too. The next call starts new ones.
        _kill_pool()
        raise RuntimeError("a worker process crashed or was killed, for "
                           "example because the system ran out of memory")
    except KeyboardInterrupt:
        _kill_pool()
        print("You pressed CTRL-C, exiting")
        sys.exit(1)
