"""Tests for the `responses` module."""
import io
import string
import unittest
from unittest import mock

import responses


class NonInteractiveResponseTest(unittest.TestCase):
    """Scoring of a guess against a known word."""

    def test_duplicate_letters(self):
        """Each letter of the word is matched at most once, exact matches first."""
        cases = [
            # (word, guess, expected)
            ('abbey', 'bobby', 'ybgbg'),
            ('robot', 'floor', 'bbygy'),
            ('crane', 'eerie', 'bbybg'),
            ('sorry', 'rrrrr', 'bbggb'),
            ('lemon', 'level', 'ggbbb'),
            ('apple', 'poppy', 'ybgbb'),
        ]
        for word, guess, expected in cases:
            with self.subTest(word=word, guess=guess):
                self.assertEqual(expected, responses.get_response_non_interactive(word, guess))

    def test_other_word_lengths(self):
        """Scoring is not tied to five-letter words."""
        self.assertEqual('yyg', responses.get_response_non_interactive('cat', 'act'))
        self.assertEqual('ggggggg', responses.get_response_non_interactive('letters', 'letters'))

    def test_dispatch_non_interactive(self):
        """`get_response` scores the guess itself in non-interactive mode."""
        with mock.patch('builtins.input') as fake_input:
            self.assertEqual('ggggg', responses.get_response(True, 'crane', 'crane', 5))
        fake_input.assert_not_called()

    def test_dispatch_interactive(self):
        """`get_response` asks the user in interactive mode."""
        with mock.patch('builtins.input', return_value='bbygg'):
            self.assertEqual('bbygg', responses.get_response(False, None, 'crane', 5))


@mock.patch('sys.stdout', new_callable=io.StringIO)
class InteractiveInputTest(unittest.TestCase):
    """Validation of what the user types."""

    def test_accepts_commands_and_normalizes(self, _stdout):
        """Commands and responses are accepted regardless of case and padding."""
        for typed, expected in [('q', 'q'), ('i', 'i'), ('c', 'c'), ('  GYBBG \n', 'gybbg')]:
            with self.subTest(typed=typed), mock.patch('builtins.input', return_value=typed):
                self.assertEqual(expected, responses.get_response_interactive(5))

    def test_reprompts_on_invalid_response(self, stdout):
        """Wrong length, unknown letters and empty input are rejected."""
        with mock.patch('builtins.input', side_effect=['gg', 'gggggg', 'abcde', '', 'bbbbb']):
            self.assertEqual('bbbbb', responses.get_response_interactive(5))
        self.assertEqual(4, stdout.getvalue().count('Invalid response'))

    def test_new_guess_is_validated(self, stdout):
        """A new guess must be letters only and of the right length."""
        with mock.patch('builtins.input', side_effect=['cat', 'cr4ne', 'cra e', ' CRANE ']):
            self.assertEqual('crane', responses.get_new_guess_interactive(5))
        self.assertEqual(3, stdout.getvalue().count('Invalid guess'))


class DisplayResponseTest(unittest.TestCase):
    """Rendering of a response as colored squares."""

    def test_renders_squares(self):
        """Each response letter maps to one square, in order."""
        with mock.patch('sys.stdout', new_callable=io.StringIO) as stdout:
            responses.display_response(False, 'gyb')
        self.assertEqual('Response: 🟩️🟨⬜️\n', stdout.getvalue())

    def test_quiet(self):
        """Nothing is printed in quiet mode."""
        with mock.patch('sys.stdout', new_callable=io.StringIO) as stdout:
            responses.display_response(True, 'gyb')
        self.assertEqual('', stdout.getvalue())


class ProcessResponseTest(unittest.TestCase):
    """Narrowing of the search space from a response."""

    def setUp(self):
        self.search_space = [set(string.ascii_lowercase) for _ in range(5)]
        self.known_letters = []

    def process(self, guess, response):
        """Apply a response to the fixtures."""
        responses.process_response(guess, response, self.search_space, self.known_letters, 5)

    def test_exact_match_fixes_position(self):
        """A green letter becomes the only option at its position."""
        self.process('crane', 'gbbbb')
        self.assertEqual({'c'}, self.search_space[0])
        self.assertEqual(['c'], self.known_letters)

    def test_partial_match_excludes_only_that_position(self):
        """A yellow letter is known, but not at the guessed position."""
        self.process('crane', 'bybbb')
        self.assertNotIn('r', self.search_space[1])
        for i in (0, 2, 3, 4):
            self.assertIn('r', self.search_space[i])
        self.assertEqual(['r'], self.known_letters)

    def test_no_match_excludes_every_position(self):
        """A gray letter is removed everywhere."""
        self.process('crane', 'bbbbb')
        for letters in self.search_space:
            self.assertEqual(set(string.ascii_lowercase) - set('crane'), letters)
        self.assertEqual([], self.known_letters)

    def test_gray_duplicate_of_green_letter(self):
        """A gray copy of a green letter keeps the green position."""
        self.process('sassy', 'gbbbb')
        self.assertEqual({'s'}, self.search_space[0])
        for i in range(1, 5):
            self.assertNotIn('s', self.search_space[i])

    def test_gray_duplicate_of_yellow_letter(self):
        """A gray copy of a yellow letter may still appear elsewhere."""
        self.process('eerie', 'ybbbb')
        self.assertNotIn('e', self.search_space[0])
        self.assertNotIn('e', self.search_space[1])
        self.assertNotIn('e', self.search_space[4])
        self.assertIn('e', self.search_space[2])

    def test_known_letters_replaced_each_round(self):
        """Known letters reflect only the latest response."""
        self.known_letters.extend(['z', 'z'])
        self.process('crane', 'ybbbb')
        self.assertEqual(['c'], self.known_letters)


if __name__ == '__main__':
    unittest.main()
