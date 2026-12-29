"""Tests for the three guessing strategies."""
import io
import math
import unittest
from unittest import mock

from constants import PARALLEL_THRESHOLD
from entropysolver import EntropySolver
from positionprobabilitysolver import PositionProbabilitySolver
from wordprobabilitysolver import WordProbabilitySolver

from tests import WORDS_DIR


class PositionProbabilitySolverTest(unittest.TestCase):
    """Guessing by letter frequency at each position."""

    words = ['abc', 'abd', 'xbd']

    def test_letter_probabilities(self):
        """Probabilities are per position."""
        probabilities = PositionProbabilitySolver.compute_letter_probabilities(self.words)
        self.assertEqual(3, len(probabilities))
        self.assertAlmostEqual(2 / 3, probabilities[0]['a'])
        self.assertAlmostEqual(1.0, probabilities[1]['b'])
        self.assertAlmostEqual(1 / 3, probabilities[2]['c'])

    def test_scores_sorted_descending(self):
        """The most typical word ranks first and is guessed."""
        solver = PositionProbabilitySolver(True, self.words)
        scores = solver.compute_word_scores(self.words)
        self.assertEqual('abd', scores[0][0])
        self.assertEqual([score for _, score in scores],
                         sorted((score for _, score in scores), reverse=True))
        self.assertEqual('abd', solver.guess(self.words))

    def test_unseen_letter_scores_zero(self):
        """Letters absent at a position add nothing."""
        solver = PositionProbabilitySolver(True, self.words)
        self.assertEqual(0, solver.compute_word_score('zzz'))


class EntropySolverTest(unittest.TestCase):
    """Guessing by the information a guess is expected to give."""

    def test_entropy_of_word(self):
        """Entropy is zero with one outcome and log(n) with n equally likely outcomes."""
        self.assertEqual(('abc', 0), EntropySolver.compute_entropy_for_word('abc', ['abc']))
        _, entropy = EntropySolver.compute_entropy_for_word('ab', ['ab', 'cd'])
        self.assertAlmostEqual(math.log(2), entropy)

    def test_most_informative_word_first(self):
        """A word that separates all candidates beats one that does not."""
        words = ['aaa', 'abc', 'bbb', 'ccc']
        scores = EntropySolver.compute_entropy(words)
        self.assertEqual('abc', scores[0][0])
        self.assertAlmostEqual(math.log(4), scores[0][1])
        self.assertEqual('abc', EntropySolver(True, words).guess(words))

    def test_cached_scores_used_for_full_list(self):
        """The first guess does not recompute entropy."""
        words = ['aaa', 'abc', 'bbb']
        solver = EntropySolver(True, words)
        with mock.patch.object(EntropySolver, 'compute_entropy') as compute:
            solver.guess(list(words))
        compute.assert_not_called()

    def test_parallel_matches_serial(self):
        """The multiprocessing path gives the same scores as the serial one."""
        path = WORDS_DIR / 'wordle-answers-alphabetical.txt'
        words = path.read_text(encoding='utf-8').split()[:PARALLEL_THRESHOLD]
        serial = EntropySolver.compute_entropy(words, parallel=False)
        parallel = EntropySolver.compute_entropy(words, parallel=True)
        # Word order among equal scores depends on which process finishes first
        self.assertEqual(sorted(serial), sorted(parallel))
        self.assertEqual([score for _, score in serial], [score for _, score in parallel])


@mock.patch('nltk.download')
class WordProbabilitySolverTest(unittest.TestCase):
    """Guessing by word frequency in a corpus, with NLTK mocked out."""

    @staticmethod
    def fake_corpus(words):
        """Build a stand-in for an NLTK corpus module."""
        return mock.Mock(words=mock.Mock(return_value=words))

    def test_corpus_words_filtered_and_lowercased(self, download):
        """Only words of the requested length are kept, across all corpora."""
        with mock.patch('nltk.corpus.brown', self.fake_corpus(['Crane', 'at', 'slate'])), \
                mock.patch('nltk.corpus.reuters', self.fake_corpus(['CRANE', 'longer'])):
            words = WordProbabilitySolver.get_corpus_words(['brown', 'reuters'], 5)
        self.assertEqual(['crane', 'slate', 'crane'], words)
        self.assertEqual([mock.call('brown'), mock.call('reuters')], download.call_args_list)

    def test_default_corpus(self, download):
        """The default corpus is used when none is given."""
        with mock.patch('nltk.corpus.brown', self.fake_corpus(['crane'])):
            self.assertEqual(['crane'], WordProbabilitySolver.get_corpus_words([], 5))
        download.assert_called_once_with('brown')

    def test_guesses_most_frequent_word(self, _download):
        """Frequency decides, and words missing from the corpus score zero."""
        corpus = self.fake_corpus(['slate', 'crane', 'crane', 'crane', 'slate', 'trace'])
        with mock.patch('nltk.corpus.brown', corpus):
            solver = WordProbabilitySolver(True, ['crane', 'slate', 'zzzzz'], ['brown'])
        self.assertAlmostEqual(0.5, solver.br_word_freq['crane'])
        self.assertEqual('crane', solver.guess(['slate', 'zzzzz', 'crane']))
        self.assertEqual('slate', solver.guess(['zzzzz', 'slate']))

    def test_prints_best_guesses_when_not_quiet(self, _download):
        """At most the top five guesses are listed."""
        words = ['aaaaa', 'bbbbb', 'ccccc', 'ddddd', 'eeeee', 'fffff']
        with mock.patch('nltk.corpus.brown', self.fake_corpus(words)):
            solver = WordProbabilitySolver(False, words, ['brown'])
        with mock.patch('sys.stdout', new_callable=io.StringIO) as stdout:
            solver.guess(words)
        self.assertEqual(5, stdout.getvalue().count('\t- '))


if __name__ == '__main__':
    unittest.main()
