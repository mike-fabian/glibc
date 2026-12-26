/* Test strcoll and wcscoll with backward runs followed by forward characters.
   Copyright (C) 2026 Free Software Foundation, Inc.
   This file is part of the GNU C Library.

   The GNU C Library is free software; you can redistribute it and/or
   modify it under the terms of the GNU Lesser General Public
   License as published by the Free Software Foundation; either
   version 2.1 of the License, or (at your option) any later version.

   The GNU C Library is distributed in the hope that it will be useful,
   but WITHOUT ANY WARRANTY; without even the implied warranty of
   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
   Lesser General Public License for more details.

   You should have received a copy of the GNU Lesser General Public
   License along with the GNU C Library; if not, see
   <https://www.gnu.org/licenses/>.  */

/* In fr_CA.UTF-8 the Latin letters are sorted backward on level 2
   (DIACRIT_BACKWARD), while for example Cyrillic letters are sorted
   forward.  strcoll used to skip the second to last character of a
   backward run of two or more characters on level 2 if the run was
   followed by a forward character.  strxfrm did not have this bug,
   so its results are used as reference.  */

#include <locale.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include <support/check.h>
#include <support/support.h>

static const char *const strings[] =
  {
    /* The Cyrillic letter "а" U+0430 is forward on level 2.  */
    "eeeа", "eeéа", "eéeа", "eééа", "éeeа", "éeéа", "ééeа", "éééа",
    "eee а", "eeé а", "eée а", "eéé а", "éee а", "éeé а", "éée а", "ééé а",
    "eéа", "éeа", "eé а", "ée а",
    "eee", "eeé", "eée", "éee",
    "air", "air@@@", "@@@air", "COOP", "co-op", "CO-OP", "coop",
    "côte", "coté", "côté", "cote", "côteа", "cotéа",
  };

#define NSTRINGS (sizeof (strings) / sizeof (strings[0]))

static int
sign (int v)
{
  return (v > 0) - (v < 0);
}

static int
do_test (void)
{
  if (setlocale (LC_ALL, "fr_CA.UTF-8") == NULL)
    FAIL_EXIT1 ("setlocale (LC_ALL, \"fr_CA.UTF-8\") failed");

  char *xfrm[NSTRINGS];
  wchar_t *wstr[NSTRINGS];
  wchar_t *wxfrm[NSTRINGS];
  for (size_t i = 0; i < NSTRINGS; ++i)
    {
      size_t n = strxfrm (NULL, strings[i], 0);
      xfrm[i] = xmalloc (n + 1);
      TEST_COMPARE (strxfrm (xfrm[i], strings[i], n + 1), n);

      n = mbstowcs (NULL, strings[i], 0);
      TEST_VERIFY_EXIT (n != (size_t) -1);
      wstr[i] = xmalloc ((n + 1) * sizeof (wchar_t));
      TEST_COMPARE (mbstowcs (wstr[i], strings[i], n + 1), n);

      n = wcsxfrm (NULL, wstr[i], 0);
      wxfrm[i] = xmalloc ((n + 1) * sizeof (wchar_t));
      TEST_COMPARE (wcsxfrm (wxfrm[i], wstr[i], n + 1), n);
    }

  /* strcoll must agree with strxfrm and wcscoll with wcsxfrm.  */
  for (size_t i = 0; i < NSTRINGS; ++i)
    for (size_t j = 0; j < NSTRINGS; ++j)
      {
	int expected = sign (strcmp (xfrm[i], xfrm[j]));
	int coll = sign (strcoll (strings[i], strings[j]));
	if (coll != expected)
	  {
	    support_record_failure ();
	    printf ("error: strcoll (\"%s\", \"%s\") = %d, strxfrm: %d\n",
		    strings[i], strings[j], coll, expected);
	  }
	expected = sign (wcscmp (wxfrm[i], wxfrm[j]));
	coll = sign (wcscoll (wstr[i], wstr[j]));
	if (coll != expected)
	  {
	    support_record_failure ();
	    printf ("error: wcscoll (\"%s\", \"%s\") = %d, wcsxfrm: %d\n",
		    strings[i], strings[j], coll, expected);
	  }
      }

  /* The accent nearer to the end of the backward run decides.  */
  TEST_VERIFY (strcoll ("eéeа", "éeeа") > 0);
  TEST_VERIFY (strcoll ("éeeа", "eéeа") < 0);
  TEST_VERIFY (wcscoll (L"eéeа", L"éeeа") > 0);
  TEST_VERIFY (wcscoll (L"éeeа", L"eéeа") < 0);

  for (size_t i = 0; i < NSTRINGS; ++i)
    {
      free (xfrm[i]);
      free (wstr[i]);
      free (wxfrm[i]);
    }
  return 0;
}

#include <support/test-driver.c>
