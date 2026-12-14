import re


WORD_PATTERN = re.compile(
    r"(?<!\w)[A-Za-z]{3,40}(?!\w)"
)

MIN_SIMILARITY = 0.30
MAX_UNKNOWN_WORDS = 12
CANDIDATE_LIMIT = 10


EXACT_WORD_QUERY = """
    SELECT EXISTS (
        SELECT 1
        FROM search_words
        WHERE word = %s
    ) AS known
"""


SUGGESTION_QUERY = """
    WITH candidates AS MATERIALIZED (
        SELECT
            word,
            frequency,
            similarity(word, %s) AS score
        FROM search_words
        ORDER BY word <-> %s
        LIMIT %s
    )
    SELECT
        word,
        score,
        frequency
    FROM candidates
    WHERE score >= %s
    ORDER BY
        score DESC,
        frequency DESC,
        word ASC
    LIMIT 1
"""


def suggest_word(cursor, word):

    cursor.execute(
        EXACT_WORD_QUERY,
        (word,),
    )

    if cursor.fetchone()["known"]:
        return None

    # Do not suggest corrections for English stopwords.

    cursor.execute("""
        SELECT numnode(
            plainto_tsquery('english', %s)
        ) AS nodes
    """, (word,))

    if cursor.fetchone()["nodes"] == 0:
        return None

    cursor.execute(
        SUGGESTION_QUERY,
        (
            word,
            word,
            CANDIDATE_LIMIT,
            MIN_SIMILARITY,
        ),
    )

    candidate = cursor.fetchone()

    if candidate is None:
        return None

    return candidate["word"]


def suggest_query(cursor, query):

    matches = list(WORD_PATTERN.finditer(query))

    unique_words = list(dict.fromkeys(
        match.group().lower()
        for match in matches
    ))

    # Bound the number of database lookups per request.

    if len(unique_words) > MAX_UNKNOWN_WORDS:
        return None

    replacements = {}

    for word in unique_words:

        replacement = suggest_word(cursor, word)

        if replacement and replacement != word:
            replacements[word] = replacement

    if not replacements:
        return None

    def replace(match):

        original = match.group()

        replacement = replacements.get(
            original.lower()
        )

        if replacement is None:
            return original

        if original.isupper():
            return replacement.upper()

        if original.istitle():
            return replacement.capitalize()

        return replacement

    corrected = WORD_PATTERN.sub(
        replace,
        query,
    )

    if corrected == query:
        return None

    return corrected
