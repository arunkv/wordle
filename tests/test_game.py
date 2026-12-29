"""Tests for the game loop in `solver` and the command line in `wordle`."""
import io
import logging
import random
import string
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest import mock

import solver as solver_module
import stats as stats_module
from positionprobabilitysolver import PositionProbabilitySolver
from responses import get_response_non_interactive, process_response

from tests import WORDS_DIR

# `wordle` creates and logs to a file in the current directory when imported
with mock.patch.object(logging, 'basicConfig'), mock.patch('os.open'), mock.patch('os.close'):
    import wordle

ANSWERS = WORDS_DIR / 'wordle-answers-alphabetical.txt'
WORDS = ['bills', 'fills', 'hills', 'mills', 'pills']


def make_args(**overrides):
    """Build the arguments that `parse_arguments` would return."""
    values = {'dict': [str(ANSWERS)], 'len': 5, 'tries': 6, 'non_interactive': True,
              'word': 'pills', 'continuous': False, 'solver': 'position', 'quiet': True,
              'profile': False}
    values.update(overrides)
    return Namespace(**values)


class TrimWordListTest(unittest.TestCase):
    """Filtering candidates by the search space and known letters."""

    def setUp(self):
        self.search_space = [set(string.ascii_lowercase) for _ in range(5)]

    def test_search_space(self):
        """Every position must hold an allowed letter."""
        self.search_space[0] = {'h', 'm'}
        self.assertEqual(['hills', 'mills'], solver_module.trim_word_list_by_search_space(
            WORDS, self.search_space, []))

    def test_known_letters_counted(self):
        """A letter known twice must appear at least twice."""
        self.assertEqual(['sassy'], solver_module.trim_word_list_by_search_space(
            ['salad', 'sassy', 'crane'], self.search_space, ['s', 's']))

    def test_answer_is_never_eliminated(self):
        """Filtering on a true response always keeps the answer."""
        words = ANSWERS.read_text(encoding='utf-8').split()
        rng = random.Random(0)
        for _ in range(300):
            answer, guess = rng.choice(words), rng.choice(words)
            search_space = [set(string.ascii_lowercase) for _ in range(5)]
            known_letters = []
            process_response(guess, get_response_non_interactive(answer, guess),
                             search_space, known_letters, 5)
            with self.subTest(answer=answer, guess=guess):
                self.assertIn(answer, solver_module.trim_word_list_by_search_space(
                    words, search_space, known_letters))


class SolverWorkerTest(unittest.TestCase):
    """A single game."""

    def setUp(self):
        self.stats = {}
        self.solver = PositionProbabilitySolver(True, WORDS)

    def play(self, args, typed=None, solver=None):
        """Play one game, feeding `typed` to any prompts."""
        with mock.patch('builtins.input', side_effect=typed or []):
            solver_module.solver_worker(
                WORDS, args.word, args, solver or self.solver, self.stats)

    def scripted(self, *guesses):
        """A solver that makes the given guesses in order."""
        return mock.Mock(guess=mock.Mock(side_effect=guesses))

    def test_solves(self):
        """A solved game is recorded and the word list is left intact."""
        words = list(WORDS)
        self.play(make_args())
        self.assertEqual(1, self.stats['played'])
        self.assertEqual(1, self.stats['solved'])
        self.assertIn('pills', self.stats['tries'])
        self.assertEqual(words, WORDS)

    def test_runs_out_of_tries(self):
        """A game that exceeds the limit is a failure."""
        self.play(make_args(tries=1), solver=self.scripted('bills'))
        self.assertEqual(['pills'], self.stats['failed'])
        self.assertNotIn('solved', self.stats)

    def test_answer_not_in_dictionary(self):
        """The game ends when no candidates remain."""
        self.play(make_args(word='zzzzz'))
        self.assertEqual(['zzzzz'], self.stats['failed'])

    def test_quit(self):
        """Quitting stops at once and asks for the answer."""
        solver = self.scripted('bills')
        self.play(make_args(non_interactive=False, word=None), ['q', 'pills'], solver)
        self.assertEqual(1, solver.guess.call_count)
        self.assertEqual(['pills'], self.stats['failed'])

    def test_rejected_word_does_not_use_a_try(self):
        """A word Wordle refuses is dropped without counting."""
        self.play(make_args(non_interactive=False, word=None, tries=1),
                  ['i', 'ggggg'], self.scripted('bills', 'pills'))
        self.assertEqual({'pills': 1}, self.stats['tries'])

    def test_choose_guess(self):
        """The user may replace the suggested guess with another candidate."""
        self.play(make_args(non_interactive=False, word=None),
                  ['c', 'mills', 'ggggg'], self.scripted('bills'))
        self.assertEqual({'mills': 1}, self.stats['tries'])

    def test_choose_guess_outside_candidates(self):
        """The chosen guess need not be a remaining candidate, and its response still counts."""
        self.play(make_args(non_interactive=False, word=None),
                  ['c', 'crane', 'bbbbb', 'ggggg'], self.scripted('bills', 'pills'))
        self.assertEqual({'pills': 2}, self.stats['tries'])


class SolveTest(unittest.TestCase):
    """The `solve` entry point, with statistics kept in a temporary directory."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        patcher = mock.patch.object(
            stats_module, 'WORDLE_STATS_FILE', str(self.directory / 'stats.json'))
        patcher.start()
        self.addCleanup(patcher.stop)

    def dictionary(self, words):
        """Write a dictionary file and return it as the `dict` argument."""
        path = self.directory / 'words.txt'
        path.write_text('\n'.join(words), encoding='utf-8')
        return [str(path)]

    def solve(self, **overrides):
        """Run `solve` and return the saved statistics."""
        with mock.patch('sys.stdout', new_callable=io.StringIO):
            solver_module.solve(make_args(**overrides))
        return stats_module.load_stats()

    def test_solvers_on_real_word_list(self):
        """Position and entropy solvers solve a real word."""
        for name in ('position', 'entropy'):
            with self.subTest(solver=name):
                stats = self.solve(solver=name, word='crane')
                self.assertIn('crane', stats['tries'])

    def test_word_solver_selected(self):
        """The `word` option builds the corpus-based solver."""
        corpus = mock.Mock(words=mock.Mock(return_value=['pills']))
        with mock.patch('nltk.download'), mock.patch('nltk.corpus.brown', corpus):
            stats = self.solve(solver='word', dict=self.dictionary(WORDS))
        self.assertEqual({'pills': 1}, stats['tries'])

    def test_word_list_filtered(self):
        """Words of other lengths and capitalized words are ignored."""
        words = ['crane', 'Paris', 'cat', 'slate', '']
        stats = self.solve(dict=self.dictionary(words), continuous=True, word=None)
        self.assertEqual({'crane', 'slate'}, set(stats['tries']))
        self.assertEqual(2, stats['played'])

    def test_statistics_accumulate(self):
        """Each run adds to the saved statistics."""
        dictionary = self.dictionary(WORDS)
        self.solve(dict=dictionary)
        self.assertEqual(2, self.solve(dict=dictionary)['played'])


class ParseArgumentsTest(unittest.TestCase):
    """Command line parsing."""

    @staticmethod
    def parse(*argv):
        """Parse the given command line."""
        with mock.patch('sys.argv', ['wordle.py', *argv]):
            return wordle.parse_arguments()

    def test_defaults(self):
        """Only the dictionary is required."""
        args = self.parse('-d', 'a.txt', 'b.txt')
        self.assertEqual(['a.txt', 'b.txt'], args.dict)
        self.assertEqual((5, 6, 'position'), (args.len, args.tries, args.solver))
        self.assertFalse(args.non_interactive or args.continuous or args.quiet)

    def test_zero_falls_back_to_default(self):
        """Zero length or tries means the default."""
        args = self.parse('-d', 'a.txt', '-l', '0', '-t', '0')
        self.assertEqual((5, 6), (args.len, args.tries))

    def test_word_is_normalized(self):
        """The word to solve is matched regardless of case and padding."""
        self.assertEqual('crane', self.parse('-d', 'a', '-n', '-w', ' CRANE ').word)

    def test_word_of_custom_length(self):
        """The word must match the requested length, not the default."""
        self.assertEqual('cat', self.parse('-d', 'a', '-n', '-w', 'cat', '-l', '3').word)

    def test_invalid_combinations(self):
        """Conflicting or incomplete options exit with an error."""
        cases = {
            'no dictionary': [],
            'non-interactive without a target': ['-d', 'a', '-n'],
            'word and continuous': ['-d', 'a', '-n', '-w', 'crane', '-c'],
            'word while interactive': ['-d', 'a', '-w', 'crane'],
            'unknown solver': ['-d', 'a', '-s', 'magic'],
            'word too short': ['-d', 'a', '-n', '-w', 'cat'],
            'word too long': ['-d', 'a', '-n', '-w', 'cranes'],
            'empty word': ['-d', 'a', '-n', '-w', ''],
        }
        for name, argv in cases.items():
            with self.subTest(name), mock.patch('sys.stderr', new_callable=io.StringIO):
                with self.assertRaises(SystemExit):
                    self.parse(*argv)


if __name__ == '__main__':
    unittest.main()
