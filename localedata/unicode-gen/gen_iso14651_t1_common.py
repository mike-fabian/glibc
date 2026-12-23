#!/usr/bin/python3
#
# Generate a iso14651_t1_common file from Unicode data.
# Copyright (C) 2026 Free Software Foundation, Inc.
# This file is part of the GNU C Library.
#
# The GNU C Library is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 2.1 of the License, or (at your option) any later version.
#
# The GNU C Library is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public
# License along with the GNU C Library; if not, see
# <https://www.gnu.org/licenses/>.

'''
Generate a iso14651_t1_common collation file usable with glibc
from the ctt.txt file downloaded from
https://www.unicode.org/Public/latest/uca/ctt.txt
'''
import collections
import itertools
import re
import sys
import unicodedata

import unicode_utils


def remove_comments_where_necessary(lines: list[str]) -> list[str]:
    new_lines: list[str] = []
    for line in lines:
        if line.startswith('% escape_char /'):
            new_lines.append('escape_char /')
        elif line.startswith('% comment_char %'):
            new_lines.append('comment_char %')
        elif line.startswith('% LC_COLLATE'):
            new_lines += [
                '% This file is part of the GNU C Library and contains locale data.',
                '% The Free Software Foundation does not claim any copyright interest',
                '% in the locale data contained in this file.  The foregoing does not',
                '% affect the license of the GNU C Library as a whole.  It does not',
                '% exempt you from the conditions of the license if your use would',
                '% otherwise be governed by that license.',
                '',
            ]
            new_lines.append('LC_COLLATE')
        elif line.startswith('% order_start forward;forward;forward;forward,position'):
            # Keep the directions the first section (formerly
            # <SPECIAL>) had before: backward on level 2.  With
            # forward, a character like <U0040> or <U002D> between
            # Latin letters splits the backward run of the Latin
            # letters on level 2 in locales defining DIACRIT_BACKWARD
            # (e.g. fr_CA), which triggers a bug in strcoll.
            #
            # Using “ifdef DIACRIT_BACKWARD … else … endif” here is
            # not possible yet: localedef does not reset its
            # conditional state when it skips an “else” branch, so the
            # next “ifdef” (the one for the <LATIN> section) would be
            # reported as a nested conditional and skipped.
            new_lines.append(
                'order_start forward;backward;forward;forward,position')
        elif line.startswith('% END LC_COLLATE'):
            new_lines.append('END LC_COLLATE')
        else:
            new_lines.append(line)
    return new_lines

def pad_five_digit_code_points_to_eight_digits(lines: list[str]) -> list[str]:
    '''
    replace all <U.....> with <U000.....> because glibc
    understands only 4 digit or 8 digit code points
    '''
    new_lines: list[str] = []
    pattern = re.compile(r'<U([0-9A-F]{5})>')
    for line in lines:
        new_lines.append(pattern.sub(r'<U000\1>', line))
    return new_lines

def expand_collation_weight_ranges(lines: list[str]) -> list[str]:
    '''
    Collation weight ranges like

    <RFB40>..<RFB41> % Symbols for first element of computed weights for core Han unified ideographs

    <RFB84>..<RFB86> % Symbols for first element of computed weights for Han unified ideographs Ext-B, ...
    <RFBC0>..<RFBE1> % Symbols for first element of computed weights for unassigned characters
    <T8000>..<TFFFF> % Symbols for second element of computed weights for Han, Tangut, Nushu and others

    don‘t work with glibc at the moment, they need to be fully expanded, for example
    like this:

    %<RFB40>..<RFB41> % Symbols for first element of computed weights for core Han unified ideographs
    <RFB40>
    <RFB41>
    '''
    new_lines: list[str] = []
    pattern = re.compile(r'^<(?P<prefix1>[RT])(?P<first>[A-Z0-9]{4})>'
                         r'\.\.'
                         r'<(?P<prefix2>[RT])(?P<last>[A-Z0-9]{4})>')
    for line in lines:
        match = pattern.match(line)
        if (match
            and match.group('prefix1') and match.group('first')
            and match.group('prefix2') and match.group('last')):
            prefix = match.group('prefix1')
            if prefix != match.group('prefix2'):
                print('ERROR: prefix mismatch!')
                sys.exit(1)
            new_lines.append(f'% {line}')
            first = int(match.group('first'), 16)
            last = int(match.group('last'), 16)
            for i in range(first, last + 1):
                new_lines.append(f'<{prefix}{i:04X}>')
        else:
            new_lines.append(line)
    return new_lines

def add_missing_collating_symbols(lines: list[str]) -> list[str]:
    '''
    The original file fails to define some collation symbols
    starting with `<S` which are later used, add them.
    '''
    new_lines: list[str] = []
    collating_symbol_pattern = re.compile(
        r'^collating-symbol (?P<first><[A-Z0-9]+>)(..(?P<last><[A-Z0-9]+>))?')
    defined_collation_symbols: set[str] = set()
    for line in lines:
        m = collating_symbol_pattern.match(line)
        if not m:
            continue
        if not m.group('last'):
            defined_collation_symbols.add(m.group('first'))
            continue
        prefix = m.group('first')[1]
        assert m.group('last')[1] == prefix, line
        first = int(m.group('first')[2:-1], 16)
        last = int(m.group('last')[2:-1], 16)
        for i in range(first, last + 1):
            defined_symbol = f'<{prefix}{i:04X}>'
            defined_collation_symbols.add(defined_symbol)
    first_level_s_weight_pattern = re.compile(r'^(?P<weight><S[0-9A-F]{4,5}>)')
    undefined_collation_symbols: set[str] = set()
    for line in lines:
        m = first_level_s_weight_pattern.match(line)
        if not m:
            continue
        weight = m.group('weight')
        if weight not in defined_collation_symbols:
            undefined_collation_symbols.add(weight)
    for line in lines:
        new_lines.append(line)
        if not line.startswith('collating-symbol <SFFFF>'):
            continue
        new_lines.append('')
        new_lines.append(
            '% These collation symbols are used later but are undefined above, define them here')
        sorted_undefined_symbols = sorted(undefined_collation_symbols,
                                          key=lambda x: (int(x[2:-1], 16)))
        for symbol in sorted_undefined_symbols:
            new_lines.append(f'collating-symbol {symbol} % was undefined in original file')
    return new_lines

def use_code_point_as_tie_break_for_ignored_characters(lines: list[str]) -> list[str]:
    '''
    Entries for characters which have “IGNORE” on all 4 levels like:

     <U0001> IGNORE;IGNORE;IGNORE;IGNORE % START OF HEADING (in ISO 6429)

    are changed into:

     <U0001> IGNORE;IGNORE;IGNORE;<U0001> % START OF HEADING (in ISO 6429)

    i.e. putting the code point of the character into the fourth level
    instead of “IGNORE”. Without that change, all such characters
    would compare equal which would make a wcscoll test case fail.
    It is better to have a clearly defined sort order even for characters
    like this so it is good to use the code point as a tie-break.

    This is an interim emulation of UCA's identical level (L5), which glibc
    does not implement yet. When L5 is available, having IGNORE
    on all 4 levels is fine and this change is not necessary.
    '''
    new_lines: list[str] = []
    pattern = re.compile(
        r'^(?P<cp><U[0-9A-F]+>) '
        r'IGNORE;IGNORE;IGNORE;IGNORE'
        r'(?P<comment> % .*)?$'
    )
    for line in lines:
        match = pattern.fullmatch(line)
        if match:
            new_lines.append(
                f"{match.group('cp')} "
                'IGNORE;IGNORE;IGNORE;'
                f"{match.group('cp')}{match.group('comment') or ''}")
            continue
        new_lines.append(line)
    return new_lines

INSERTIONS_BEFORE_ANCHOR: tuple[tuple[str, tuple[str, ...]], ...] = (
    ('% Keep <SFFFF> at the end of this list.',
     ('% Convenience first level collation symbols added here',
      '% to make tailoring easier using rules similar to those in CLDR.',
      '',
      'collating-symbol <BEFORE-A>',
      'collating-symbol <AFTER-A>',
      'collating-symbol <BEFORE-B>',
      'collating-symbol <AFTER-B>',
      'collating-symbol <BEFORE-C>',
      'collating-symbol <AFTER-C>',
      'collating-symbol <BEFORE-D>',
      'collating-symbol <AFTER-D>',
      'collating-symbol <BEFORE-E>',
      'collating-symbol <AFTER-E>',
      'collating-symbol <BEFORE-F>',
      'collating-symbol <AFTER-F>',
      'collating-symbol <BEFORE-G>',
      'collating-symbol <AFTER-G>',
      'collating-symbol <BEFORE-H>',
      'collating-symbol <AFTER-H>',
      'collating-symbol <BEFORE-I>',
      'collating-symbol <AFTER-I>',
      'collating-symbol <BEFORE-J>',
      'collating-symbol <AFTER-J>',
      'collating-symbol <BEFORE-K>',
      'collating-symbol <AFTER-K>',
      'collating-symbol <BEFORE-L>',
      'collating-symbol <AFTER-L>',
      'collating-symbol <BEFORE-M>',
      'collating-symbol <AFTER-M>',
      'collating-symbol <BEFORE-N>',
      'collating-symbol <AFTER-N>',
      'collating-symbol <BEFORE-O>',
      'collating-symbol <AFTER-O>',
      'collating-symbol <BEFORE-P>',
      'collating-symbol <AFTER-P>',
      'collating-symbol <BEFORE-Q>',
      'collating-symbol <AFTER-Q>',
      'collating-symbol <BEFORE-R>',
      'collating-symbol <AFTER-R>',
      'collating-symbol <BEFORE-S>',
      'collating-symbol <AFTER-S>',
      'collating-symbol <BEFORE-T>',
      'collating-symbol <AFTER-T>',
      'collating-symbol <BEFORE-U>',
      'collating-symbol <AFTER-U>',
      'collating-symbol <BEFORE-V>',
      'collating-symbol <AFTER-V>',
      'collating-symbol <BEFORE-W>',
      'collating-symbol <AFTER-W>',
      'collating-symbol <BEFORE-X>',
      'collating-symbol <AFTER-X>',
      'collating-symbol <BEFORE-Y>',
      'collating-symbol <AFTER-Y>',
      'collating-symbol <BEFORE-Z>',
      'collating-symbol <AFTER-Z>',
      'collating-symbol <BEFORE-THORN>',
      'collating-symbol <AFTER-THORN>',
      'collating-symbol <BEFORE-EZH>',
      'collating-symbol <AFTER-EZH>',
      'collating-symbol <BEFORE-LATIN>',
      'collating-symbol <AFTER-LATIN>',
      '',
      )),
    ('<S0061> % LATIN SMALL LETTER A',
     ('<BEFORE-LATIN>',
      '<BEFORE-A>',
      )),
    ('<S0062> % LATIN SMALL LETTER B',
     ('<AFTER-A>',
      '<BEFORE-B>',
      )),
    ('<S0063> % LATIN SMALL LETTER C',
     ('<AFTER-B>',
      '<BEFORE-C>',
      )),
    ('<S0064> % LATIN SMALL LETTER D',
     ('<AFTER-C>',
      '<BEFORE-D>',
      )),
    ('<S0065> % LATIN SMALL LETTER E',
     ('<AFTER-D>',
      '<BEFORE-E>',
      )),
    ('<S0066> % LATIN SMALL LETTER F',
     ('<AFTER-E>',
      '<BEFORE-F>',
      )),
    ('<S0067> % LATIN SMALL LETTER G',
     ('<AFTER-F>',
      '<BEFORE-G>',
      )),
    ('<S0068> % LATIN SMALL LETTER H',
     ('<AFTER-G>',
      '<BEFORE-H>',
      )),
    ('<S0069> % LATIN SMALL LETTER I',
     ('<AFTER-H>',
      '<BEFORE-I>',
      )),
    ('<S006A> % LATIN SMALL LETTER J',
     ('<AFTER-I>',
      '<BEFORE-J>',
      )),
    ('<S006B> % LATIN SMALL LETTER K',
     ('<AFTER-J>',
      '<BEFORE-K>',
      )),
    ('<S006C> % LATIN SMALL LETTER L',
     ('<AFTER-K>',
      '<BEFORE-L>',
      )),
    ('<S006D> % LATIN SMALL LETTER M',
     ('<AFTER-L>',
      '<BEFORE-M>',
      )),
    ('<S006E> % LATIN SMALL LETTER N',
     ('<AFTER-M>',
      '<BEFORE-N>',
      )),
    ('<S006F> % LATIN SMALL LETTER O',
     ('<AFTER-N>',
      '<BEFORE-O>',
      )),
    ('<S0070> % LATIN SMALL LETTER P',
     ('<AFTER-O>',
      '<BEFORE-P>',
      )),
    ('<S0071> % LATIN SMALL LETTER Q',
     ('<AFTER-P>',
      '<BEFORE-Q>',
      )),
    ('<S0072> % LATIN SMALL LETTER R',
     ('<AFTER-Q>',
      '<BEFORE-R>',
      )),
    ('<S0073> % LATIN SMALL LETTER S',
     ('<AFTER-R>',
      '<BEFORE-S>',
      )),
    ('<S0074> % LATIN SMALL LETTER T',
     ('<AFTER-S>',
      '<BEFORE-T>',
      )),
    ('<S0075> % LATIN SMALL LETTER U',
     ('<AFTER-T>',
      '<BEFORE-U>',
      )),
    ('<S0076> % LATIN SMALL LETTER V',
     ('<AFTER-U>',
      '<BEFORE-V>',
      )),
    ('<S0077> % LATIN SMALL LETTER W',
     ('<AFTER-V>',
      '<BEFORE-W>',
      )),
    ('<S0078> % LATIN SMALL LETTER X',
     ('<AFTER-W>',
      '<BEFORE-X>',
      )),
    ('<S0079> % LATIN SMALL LETTER Y',
     ('<AFTER-X>',
      '<BEFORE-Y>',
      )),
    ('<S007A> % LATIN SMALL LETTER Z',
     ('<AFTER-Y>',
      '<BEFORE-Z>',
      )),
    ('<S0292> % LATIN SMALL LETTER EZH',
     ('<AFTER-Z>',
      '<BEFORE-EZH>',
      )),
    ('<S00FE> % LATIN SMALL LETTER THORN',
     ('<AFTER-EZH>',
      '<BEFORE-THORN>',
      )),
    ('<S01BF> % LATIN LETTER WYNN',
     ('<AFTER-THORN>',
      )),
    ('<S03B1> % GREEK SMALL LETTER ALPHA',
     ('<AFTER-LATIN>',
      )),
    ('% Declaration of collating symbols',
     ('% Declaration of scripts',
      'script <SPECIAL>',
      'script <LATIN>',
      'script <TIFINAGH>',
      'script <ARAB>',
      'script <HEBREU>',
      'script <GREC>',
      'script <CYRIL>',
      'script <ARMENIAN>',
      'script <GEORGIAN>',
      'script <DEVANAGARI>',
      'script <GUJARATI>',
      'script <ORIYA>',
      'script <TELUGU>',
      'script <GURUMUKHI>',
      'script <KANNADA>',
      'script <TAMIL>',
      'script <SINHALA>',
      'script <MALAYALAM>',
      'script <BENGALI>',
      'script <MYANMAR>',
      'script <TIBETAN>',
      'script <Ethi>',
      '',
      )),
    ('<U0061> <S0061>;<BASE>;<MIN>;<SFFFF> % LATIN SMALL LETTER A',
     ('order_end',
      'ifdef DIACRIT_BACKWARD',
      'order_start <LATIN>;forward;backward;forward;forward,position',
      'else',
      'order_start <LATIN>;forward;forward;forward;forward,position',
      'endif',
      )),
    ('<U03B1> <S03B1>;<BASE>;<MIN>;<SFFFF> % GREEK SMALL LETTER ALPHA',
     ('order_end',
      'order_start <GREC>;forward;forward;forward;forward,position',
      )),
    ('<U0430> <S0430>;<BASE>;<MIN>;<SFFFF> % CYRILLIC SMALL LETTER A',
     ('order_end',
      'order_start <CYRIL>;forward;forward;forward;forward,position',
      )),
    ('<U10D0> <S10D0>;<BASE>;<MIN>;<SFFFF> % GEORGIAN LETTER AN',
     ('order_end',
      'order_start <GEORGIAN>;forward;forward;forward;forward,position',
      )),
    ('<U0561> <S0561>;<BASE>;<MIN>;<SFFFF> % ARMENIAN SMALL LETTER AYB',
     ('order_end',
      'order_start <ARMENIAN>;forward;forward;forward;forward,position',
      )),
    ('<U05D0> <S05D0>;<BASE>;<MIN>;<SFFFF> % HEBREW LETTER ALEF',
     ('order_end',
      'order_start <HEBREU>;forward;forward;forward;forward,position',
      )),
    ('<U0621> <S0621>;<BASE>;<MIN>;<SFFFF> % ARABIC LETTER HAMZA',
     ('order_end',
      'order_start <ARAB>;forward;forward;forward;forward,position',
      )),
    ('<U2D30> <S2D30>;<BASE>;<MIN>;<SFFFF> % TIFINAGH LETTER YA',
     ('order_end',
      'order_start <TIFINAGH>;forward;forward;forward;forward,position',
      )),
    ('<U1200> <S1200>;<BASE>;<MIN>;<SFFFF> % ETHIOPIC SYLLABLE HA',
     ('order_end',
      'order_start <Ethi>;forward;forward;forward;forward,position',
      )),
    ('<U0950> <S0950>;<BASE>;<MIN>;<SFFFF> % DEVANAGARI OM',
     ('order_end',
      'order_start <DEVANAGARI>;forward;forward;forward;forward,position',
      )),
    ('<U0980> <S0980>;<BASE>;<MIN>;<SFFFF> % BENGALI ANJI',
     ('order_end',
      'order_start <BENGALI>;forward;forward;forward;forward,position',
      )),
    ('<U0A74> <S0A74>;<BASE>;<MIN>;<SFFFF> % GURMUKHI EK ONKAR',
     ('order_end',
      'order_start <GURUMUKHI>;forward;forward;forward;forward,position',
      )),
    ('<U0AD0> <S0AD0>;<BASE>;<MIN>;<SFFFF> % GUJARATI OM',
     ('order_end',
      'order_start <GUJARATI>;forward;forward;forward;forward,position',
      )),
    ('<U0B05> <S0B05>;<BASE>;<MIN>;<SFFFF> % ORIYA LETTER A',
     ('order_end',
      'order_start <ORIYA>;forward;forward;forward;forward,position',
      )),
    ('<U0BD0> <S0BD0>;<BASE>;<MIN>;<SFFFF> % TAMIL OM',
     ('order_end',
      'order_start <TAMIL>;forward;forward;forward;forward,position',
      )),
    ('<U0C05> <S0C05>;<BASE>;<MIN>;<SFFFF> % TELUGU LETTER A',
     ('order_end',
      'order_start <TELUGU>;forward;forward;forward;forward,position',
      )),
    ('<U0C85> <S0C85>;<BASE>;<MIN>;<SFFFF> % KANNADA LETTER A',
     ('order_end',
      'order_start <KANNADA>;forward;forward;forward;forward,position',
      )),
    ('<U0D05> <S0D05>;<BASE>;<MIN>;<SFFFF> % MALAYALAM LETTER A',
     ('order_end',
      'order_start <MALAYALAM>;forward;forward;forward;forward,position',
      )),
    ('<U0D85> <S0D85>;<BASE>;<MIN>;<SFFFF> % SINHALA LETTER AYANNA',
     ('order_end',
      'order_start <SINHALA>;forward;forward;forward;forward,position',
      )),
    ('<U0F40> <S0F40>;<BASE>;<MIN>;<SFFFF> % TIBETAN LETTER KA',
     ('order_end',
      'order_start <TIBETAN>;forward;forward;forward;forward,position',
      )),
    ('<U1000> <S1000>;<BASE>;<MIN>;<SFFFF> % MYANMAR LETTER KA',
     ('order_end',
      'order_start <MYANMAR>;forward;forward;forward;forward,position',
      )),
)

def insert_before_anchor(
        lines: list[str],
        anchor: str,
        insert_lines: tuple[str, ...],
) -> list[str]:
    '''
    Insert a list of lines before a line matching “anchor”
    '''
    new_lines: list[str] = []
    found = False
    for line in lines:
        if line == anchor:
            found = True
            new_lines.extend(insert_lines)
        new_lines.append(line)
    if not found:
        print(f'ERROR: insertion point not found: “{anchor}”')
        sys.exit(1)
    return new_lines

def replace_sffff_in_level_4_with_code_point(lines: list[str]) -> list[str]:
    '''Tie break level 4 collation weights with the code point

    There are many characters which have have completely identical collation weights, for
    example:

    <U0001D7CF> <S0031>;<BASE>;<FONT>;<SFFFF> % MATHEMATICAL BOLD DIGIT ONE
    <U0001D7D9> <S0031>;<BASE>;<FONT>;<SFFFF> % MATHEMATICAL DOUBLE-STRUCK DIGIT ONE

    <U2469> "<S0031><S0030>";"<BASE><BASE>";"<CIRCLE><CIRCLE>";"<SFFFF><SFFFF>" % CIRCLED NUMBER TEN
    <U24FE> "<S0031><S0030>";"<BASE><BASE>";"<CIRCLE><CIRCLE>";"<SFFFF><SFFFF>" % DOUBLE CIRCLED NUMBER TEN

    Because <SFFFF> is the "guaranteed largest" collating symbol, these
    characters tie through all four levels glibc implements, so their
    relative order is not deterministic and several collate-test cases fail.

    Fix this by replacing every <SFFFF> in the level-4 weight with the
    character's own code point, taken from the first field of the line.
    This gives each character a unique level-4 weight and restores a total,
    deterministic order (Well, it tried to restore a total deterministic
    order but missed some cases where the weight still wasn't unique,
    the later commit
    “iso14651_t1_common: make level 4 unique and match decompositions”
    fixes the remaining cases).

    This is an interim emulation of UCA's identical level (L5), which glibc
    does not implement yet. When L5 is available, the <SFFFF> substitution
    should be reverted.

    Note: this also adopts the level-4 weights from the original file,
    which includes parenthesized forms such as "<S0028><U249C><S0029>"
    for PARENTHESIZED LATIN SMALL LETTER A. Because the leading
    level-4 symbol of such weights is <S0028> rather than the code
    point, the tie-break order of characters that share levels 1-3
    with a parenthesized form changes (e.g. U+249C now sorts before
    U+0363). This is expected and follows from the weights in the
    original file; the affected collate-test expected outputs have
    been updated accordingly.
    '''
    new_lines: list[str] = []
    pattern = re.compile(
        r'^(?P<cp><U[0-9A-F]+>)'
        r'(?P<f1> [^;]*);'
        r'(?P<f2>"?[^;]*"?);'
        r'(?P<f3>"?[^;]*"?);'
        r'(?P<f4>"?[^;]*"?)'          # quoted or unquoted
        r'(?P<comment> % .*)?$'
    )
    for line in lines:
        match = pattern.fullmatch(line)
        if not match:
            new_lines.append(line)
            continue
        f4 = match.group('f4')
        if '<SFFFF>' not in f4:
            new_lines.append(line)
            continue
        new_f4 = f4.replace('<SFFFF>', match.group('cp'))
        new_lines.append(
                f"{match.group('cp')}"
                f"{match.group('f1')};"
                f"{match.group('f2')};"
                f"{match.group('f3')};"
                f"{new_f4}{match.group('comment') or ''}")
    return new_lines

def cps(name: str) -> list[int]:
    '''
    Examples:

    >>> cps('<U006C_00B7>')
    [108, 183]
    >>> cps('<U0140>')
    [320]
    '''
    return [int(x, 16) for x in name[2:-1].split('_')]

def ucp(cp: int) -> str:
    '''
    Returns a code point string usable by glibc for a codepoint
    gives as integer.
    '''
    return f'<U{cp:04X}>' if cp <= 0xFFFF else f'<U{cp:08X}>'

def quote(syms: list[str]) -> str:
    '''
    Examples:
    >>> quote(['<S006C>'])
    '<S006C>'
    >>> quote(['<S006C>', '<S006C>'])
    '"<S006C><S006C>"'
    '''
    return syms[0] if len(syms) == 1 else '"' + ''.join(syms) + '"'

def make_level4_unique_and_match_decompositions(lines: list[str]) -> list[str]:
    '''
    This replaces the remaining <SFFFF> in level 4 to make level 4 unique.

    This is an interim emulation of UCA's identical level (L5), which glibc
    does not implement yet. When L5 is available, the <SFFFF> substitution
    should be reverted.
    '''
    # Fill a decompositions dictionary from the collating-element lines:
    # Examples of collating-element lines:
    # collating-element <U004C_00B7> from "<U004C><U00B7>" % decomposition of LATIN CAPITAL LETTER L WITH MIDDLE DOT
    # collating-element <U0E40_0E01> from "<U0E40><U0E01>" % collation-element for reordered Thai syllable
    collating_element_pattern = re.compile(
        r'^collating-element (?P<name><U[0-9A-F_]+>) from "(?P<seq>[^"]*)"'
        r' % (?P<comment>.*)$')
    # The decompositions dict contains
    # contraction name -> precomposed character, for example:
    # '<U004C_00B7>': 'Ŀ'
    # The precomposed characters is parsed out of the comment:
    # unicodedata.lookup('LATIN CAPITAL LETTER L WITH MIDDLE DOT') -> 'Ŀ'
    decompositions: dict[str, str] = {}
    for line in lines:
        m = collating_element_pattern.match(line)
        if m and m.group('comment').startswith('decomposition of '):
            decompositions[m.group('name')] = unicodedata.lookup(
                m.group('comment')[len('decomposition of '):].strip())


    # Match all lines containing weights and store the results in the
    # dictionaries `parsed` and `by_weight_name`. Weight lines look like these examples:
    # <U0140>  <S006C>;"<BASE><VRNT1>";"<MIN><MIN>";"<U0140><U0140>" % LATIN SMALL LETTER L WITH MIDDLE DOT
    # <U006C_00B7> <S006C>;"<BASE><VRNT1>";"<MIN><MIN>";"<SFFFF><SFFFF>" % LATIN SMALL LETTER L W
    weight_line_pattern = re.compile(
        r'^(?P<name><U[0-9A-F]+(?:_[0-9A-F]+)*>)'
        r'(?P<f1> [^;]*);(?P<f2>[^;]*);(?P<f3>[^;]*);(?P<f4>[^ ]*)'
        r'(?P<comment> % .*)?$')
    parsed: dict[int, re.Match[str]] = {}
    by_weight_name: dict[str, int] = {} # weight name -> line index
    for i, line in enumerate(lines):
        m = weight_line_pattern.match(line)
        if m:
            assert m.group('name') not in by_weight_name, m.group('name')
            parsed[i] = m
            by_weight_name[m.group('name')] = i

    def rebuild(i: int, f4: str) -> None:
        m = parsed[i]
        lines[i] = (m.group('name') + m.group('f1') + ';' + m.group('f2')
                    + ';' + m.group('f3') + ';' + f4
                    + (m.group('comment') or ''))
        m = weight_line_pattern.match(lines[i])
        assert m is not None
        parsed[i] = m

    symbol_pattern = re.compile(r'<[^>]+>')

    # Fix contractions still carrying <SFFFF>:
    for i, m in list(parsed.items()):
        name = m.group('name')
        if '_' not in name or '<SFFFF>' not in m.group('f4'):
            # if '_' not in name the '<SFFFF>' has already
            # been replaced by replace_sffff_in_level_4_with_code_point()
            continue
        comps = cps(name)
        if name in decompositions:
            # Use the precomposed character's level 4 so that the
            # decomposed and precomposed forms compare equal, as it has been done in
            # glibc master always. Let’s continue to do that.
            # For example:
            # <U0140>  <S006C>;"<BASE><VRNT1>";"<MIN><MIN>";"<U0140><U0140>" % LATIN SMALL LETTER L WITH MIDDLE DOT
            # <U006C_00B7> <S006C>;"<BASE><VRNT1>";"<MIN><MIN>";"<SFFFF><SFFFF>" % LATIN SMALL LETTER L WITH MIDDLE DOT
            # should get the same level 4 weight
            seq = ''.join(map(chr, comps))
            pre = decompositions[name]
            assert unicodedata.normalize('NFKD', pre) == \
                unicodedata.normalize('NFKD', seq), name
            j = by_weight_name[ucp(ord(pre))]
            pm = parsed[j]
            for k in ('f1', 'f2', 'f3'):
                assert m.group(k) == pm.group(k), \
                    (k, name, m.group(k), pm.group('name'), pm.group(k))
            rebuild(i, pm.group('f4'))
        else:
            # Reordered syllable (Thai, Lao, Tai Viet, Tai Lue, ...):
            # find the order of the components whose concatenated
            # level-1 weights give the contraction's level 1, and
            # concatenate their level-4 weights in that order.  For
            # two single-weight components this is the code points in
            # level-1 order, as glibc master always did.
            want = symbol_pattern.findall(m.group('f1'))
            new_f4 = None
            for perm in itertools.permutations(comps):
                rows = [parsed[by_weight_name[ucp(c)]] for c in perm]
                if [s for r in rows
                        for s in symbol_pattern.findall(r.group('f1'))] == want:
                    new_f4 = [s for r in rows
                              for s in symbol_pattern.findall(r.group('f4'))]
                    break
            assert new_f4 is not None, name
            assert len(new_f4) == len(symbol_pattern.findall(m.group('f4'))), name
            assert '<SFFFF>' not in new_f4, name
            rebuild(i, quote(new_f4))

    # Search lines with identical weights on all four levels. Append
    # the character's own code point to level 4 as a tie-breaker.  The
    # original level-4 symbol stays first, so the original order among different
    # symbols is kept and only true ties are broken.  Decomposition
    # contractions are meant to equal their precomposed character and
    # are left alone.
    groups = collections.defaultdict(list)
    for i, m in parsed.items():
        if m.group('name') in decompositions:
            continue
        key = (m.group('f1'), m.group('f2'), m.group('f3'), m.group('f4'))
        groups[key].append(i)
    for members in groups.values():
        if len(members) < 2:
            continue
        for i in members:
            m = parsed[i]
            assert '_' not in m.group('name'), m.group('name')
            f4 = symbol_pattern.findall(m.group('f4')) + [m.group('name')]
            rebuild(i, quote(f4))
    return lines

def reorder_latin(lines: list[str]) -> list[str]:
    '''
    Reorders the lines in the Latin range. Reordering is done
    as follows:

    - First, lowercase characters, together with characters which are
      neither lowercase nor uppercase (or both) and whose name does
      not contain the word CAPITAL.
    - Next, uppercase characters, together with characters which are
      neither lowercase nor uppercase (or both) and whose name does
      contain the word CAPITAL.

    This de-interleaves the lowercase and uppercase letters in the
    but only for LATIN script.

    Lowercase and uppercase are decided with unicode_utils.is_lower()
    and unicode_utils.is_upper(), which are also used to generate the
    tables for iswlower() and iswupper() in glibc.  The data in
    unicode_utils must have been filled from UnicodeData.txt and
    DerivedCoreProperties.txt of the same Unicode version as ctt.txt.
    Python’s str.islower() and str.isupper() are not used because
    they depend on the Unicode version of the Python interpreter.
    '''
    start_latin_pattern = re.compile(r'^<U0061>.*% LATIN SMALL LETTER A')
    start_greek_pattern = re.compile(r'^<U03B1>.*% GREEK SMALL LETTER ALPHA')
    start_latin_index = 0
    start_greek_index = 0
    for i, line in enumerate(lines):
        m = start_latin_pattern.match(line)
        if m:
            start_latin_index = i
        m = start_greek_pattern.match(line)
        if m:
            start_greek_index = i
    lines_before_latin = lines[0:start_latin_index]
    lines_latin = lines[start_latin_index:start_greek_index]
    lines_after_latin = lines[start_greek_index:]
    lines_latin_lower: list[str] = []
    lines_latin_upper: list[str] = []
    entries: list[tuple[str, bool, bool]] = []
    for line in lines_latin:
        end = line.index('>', 2)
        code_point = int(line[2:end].split('_', maxsplit=1)[0], 16)
        # A code point unknown to UnicodeData.txt means that
        # UnicodeData.txt is from an older Unicode version than ctt.txt.
        assert code_point in unicode_utils.UNICODE_ATTRIBUTES, \
            f'{code_point:04X} not in UnicodeData.txt: {line}'
        entries.append((line,
                        unicode_utils.is_lower(code_point),
                        unicode_utils.is_upper(code_point)))
    for line, is_lower, is_upper in entries:
        if ((is_lower and not is_upper)
            or (not is_lower and not is_upper and not 'CAPITAL' in line)
            or (is_lower and is_upper and not 'CAPITAL' in line)):
            lines_latin_lower.append(line)
    for line, is_lower, is_upper in entries:
        if ((not is_lower and is_upper)
            or (not is_lower and not is_upper and 'CAPITAL' in line)
            or (is_lower and is_upper and 'CAPITAL' in line)):
            lines_latin_upper.append(line)
    assert len(lines_latin_lower) + len(lines_latin_upper) == len(lines_latin)
    return lines_before_latin + lines_latin_lower + lines_latin_upper + lines_after_latin

def main(path: str,
         unicode_data_file: str = 'UnicodeData.txt',
         derived_core_properties_file: str = 'DerivedCoreProperties.txt') -> None:
    unicode_utils.fill_attributes(unicode_data_file)
    unicode_utils.fill_derived_core_properties(derived_core_properties_file)
    lines: list[str] = []
    with open(path, encoding='utf-8') as f:
        lines = f.read().split('\n')

    # Order of the following transformations is important:
    lines = reorder_latin(lines)
    for insertion in INSERTIONS_BEFORE_ANCHOR:
        lines = insert_before_anchor(lines, insertion[0], insertion[1])
    lines = remove_comments_where_necessary(lines)
    lines = expand_collation_weight_ranges(lines)
    lines = add_missing_collating_symbols(lines)
    lines = pad_five_digit_code_points_to_eight_digits(lines)
    lines = use_code_point_as_tie_break_for_ignored_characters(lines)
    lines = replace_sffff_in_level_4_with_code_point(lines)
    lines = make_level4_unique_and_match_decompositions(lines)

    with open('iso14651_t1_common', 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

if __name__ == '__main__':
    import doctest  # pylint: disable=import-outside-toplevel
    flags = doctest.REPORT_NDIFF #|doctest.FAIL_FAST
    (_failed, _attempted) = doctest.testmod(optionflags=flags)
    main(*sys.argv[1:4])
