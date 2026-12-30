"""Tests for the `stats`, `utils` and `wordlist` modules."""
import io
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest import mock

import stats as stats_module
import utils
import wordlist


class UtilsTest(unittest.TestCase):
    """Printing and chunking helpers."""

    def test_quiet_print(self):
        """Output appears only when not quiet."""
        with mock.patch('sys.stdout', new_callable=io.StringIO) as stdout:
            utils.quiet_print(True, 'hidden')
            utils.quiet_print(False, 'shown', 'too', sep='-')
        self.assertEqual('shown-too\n', stdout.getvalue())

    def test_print_best_guesses_quiet(self):
        """Nothing is printed in quiet mode."""
        with mock.patch('sys.stdout', new_callable=io.StringIO) as stdout:
            utils.print_best_guesses(True, [('crane', 1.0)])
        self.assertEqual('', stdout.getvalue())

    def test_chunk_list(self):
        """The second argument is the chunk size; the last chunk may be short."""
        self.assertEqual([[1, 2], [3, 4], [5]], list(utils.chunk_list([1, 2, 3, 4, 5], 2)))
        self.assertEqual([], list(utils.chunk_list([], 3)))


class StatsPersistenceTest(unittest.TestCase):
    """Loading and saving the statistics file, in a temporary directory."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'stats.json'
        patcher = mock.patch.object(stats_module, 'WORDLE_STATS_FILE', str(self.path))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_round_trip(self):
        """Saved statistics load back unchanged."""
        data = {'played': 2, 'solved': 1, 'tries': {'crane': 3}, 'failed': ['slate']}
        stats_module.save_stats(data)
        self.assertEqual(data, stats_module.load_stats())

    def test_missing_file(self):
        """A missing file yields empty statistics."""
        self.assertEqual({}, stats_module.load_stats())

    def test_corrupt_file(self):
        """A corrupt file yields empty statistics."""
        self.path.write_text('{not json', encoding='utf-8')
        self.assertEqual({}, stats_module.load_stats())


class StatsUpdateTest(unittest.TestCase):
    """Bookkeeping after each game."""

    def test_running_average(self):
        """The average covers every solved game."""
        stats = {}
        for word, tries in [('crane', 3), ('slate', 5), ('trace', 4)]:
            stats_module.update_solved_stats(stats, word, tries)
        self.assertEqual(3, stats['solved'])
        self.assertAlmostEqual(4.0, stats['average_tries'])
        self.assertEqual({'crane': 3, 'slate': 5, 'trace': 4}, stats['tries'])

    def test_failed_words_sorted_and_unique(self):
        """Failed words are recorded once, in order."""
        stats = {'failed': ['slate']}
        args = Namespace(non_interactive=True)
        stats_module.update_failed_stats('crane', args, stats)
        stats_module.update_failed_stats('slate', args, stats)
        self.assertEqual(['crane', 'slate'], stats['failed'])

    def test_failed_word_asked_in_interactive_mode(self):
        """The user supplies the word, and may skip it."""
        stats = {}
        args = Namespace(non_interactive=False)
        with mock.patch('builtins.input', side_effect=['crane', '']):
            stats_module.update_failed_stats(None, args, stats)
            stats_module.update_failed_stats(None, args, stats)
        self.assertEqual(['crane'], stats['failed'])

    def test_finalize(self):
        """A solution counts as solved; no solution counts as failed."""
        stats = {}
        args = Namespace(non_interactive=True, quiet=True)
        stats_module.finalize_stats('crane', args, stats, 'crane', 2)
        stats_module.finalize_stats('slate', args, stats, None, 6)
        self.assertEqual(1, stats['solved'])
        self.assertEqual(['slate'], stats['failed'])

    def test_display(self):
        """Derived figures are computed from the totals."""
        stats = {'played': 4, 'solved': 3, 'average_tries': 3.5, 'solve_time': 0.2}
        with mock.patch('sys.stdout', new_callable=io.StringIO) as stdout:
            stats_module.display_stats(stats)
        for line in ['Games Played: 4', 'Games Solved: 3', 'Average Tries: 3.50',
                     'Success Rate: 75.0 %', 'Solve Time Per Game: 50 ms']:
            self.assertIn(line, stdout.getvalue())

    def test_display_empty(self):
        """With no games there is no rate to divide."""
        with mock.patch('sys.stdout', new_callable=io.StringIO) as stdout:
            stats_module.display_stats({})
        self.assertNotIn('Success Rate', stdout.getvalue())


class WordListTest(unittest.TestCase):
    """Reading dictionaries, falling back to NLTK."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def write(self, name, text):
        """Create a dictionary file and return its path."""
        path = self.directory / name
        path.write_text(text, encoding='utf-8')
        return str(path)

    def test_files_are_merged(self):
        """Words are stripped and de-duplicated across files."""
        paths = [self.write('a.txt', 'crane\n  slate  \n'), self.write('b.txt', 'slate\ntrace')]
        self.assertEqual({'crane', 'slate', 'trace'}, wordlist.get_word_list(paths))

    def test_missing_file_is_skipped(self):
        """A bad path is reported and the other files are still used."""
        paths = [str(self.directory / 'nope.txt'), self.write('a.txt', 'crane\n')]
        with mock.patch('sys.stdout', new_callable=io.StringIO) as stdout:
            self.assertEqual({'crane'}, wordlist.get_word_list(paths))
        self.assertIn('not found', stdout.getvalue())

    def test_nltk_fallback(self):
        """With no words from files, the NLTK corpus is used."""
        with mock.patch('nltk.corpus.words', mock.Mock(words=lambda: ['crane'])), \
                mock.patch('nltk.download') as download:
            self.assertEqual(['crane'], wordlist.get_word_list([]))
        download.assert_not_called()

    def test_nltk_downloaded_when_missing(self):
        """The corpus is downloaded once if it is not installed."""
        corpus = mock.Mock()
        corpus.words.side_effect = [LookupError, ['crane']]
        with mock.patch('nltk.corpus.words', corpus), mock.patch('nltk.download') as download:
            self.assertEqual(['crane'], wordlist.get_word_list([]))
        download.assert_called_once_with('words')


if __name__ == '__main__':
    unittest.main()
