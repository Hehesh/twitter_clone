import re


WORD_PATTERN = re.compile(
    r"(?<!\w)[A-Za-z]{3,40}(?!\w)"
)

MIN_SIMILARITY = 0.30
MAX_UNKNOWN_WORDS = 12
CANDIDATE_LIMIT = 500


EXACT_WORD_QUERY = """
    SELECT EXISTS (
        SELECT 1
        FROM search_words
        WHERE word = %s
    ) AS known
"""


SUGGESTION_QUERY = """
    SELECT
        word,
        frequency,
        similarity(word, %s) AS score
    FROM search_words
    WHERE frequency >= 5
      AND word %% %s
      AND similarity(word, %s) >= %s
    ORDER BY frequency DESC, word ASC
    LIMIT %s
"""


def edit_distance(source, target):

    # Optimal string alignment distance.
    # Supports insertion, deletion, substitution
    # and adjacent character transposition.

    rows = len(source) + 1
    cols = len(target) + 1

    dp = [
        [0] * cols
        for _ in range(rows)
    ]

    for i in range(rows):
        dp[i][0] = i

    for j in range(cols):
        dp[0][j] = j

    for i in range(1, rows):

        for j in range(1, cols):

            cost = int(
                source[i - 1] != target[j - 1]
            )

            dp[i][j] = min(
                dp[i - 1][j] + 1,
                dp[i][j - 1] + 1,
                dp[i - 1][j - 1] + cost,
            )

            if (
                i > 1
                and j > 1
                and source[i - 1] == target[j - 2]
                and source[i - 2] == target[j - 1]
            ):
                dp[i][j] = min(
                    dp[i][j],
                    dp[i - 2][j - 2] + 1,
                )

    return dp[-1][-1]


def suggest_word(cursor, word):

    cursor.execute(
        EXACT_WORD_QUERY,
        (word,),
    )

    if cursor.fetchone()["known"]:
        return None

    cursor.execute("""
        SELECT numnode(
            plainto_tsquery('english', %s)
        ) AS nodes
    """, (word,))

    if cursor.fetchone()["nodes"] == 0:
        return None

    cursor.execute("""
        SELECT set_config(
            'pg_trgm.similarity_threshold',
            '0.30',
            true
        )
    """)

    cursor.execute(
        SUGGESTION_QUERY,
        (
            word,
            word,
            word,
            MIN_SIMILARITY,
            CANDIDATE_LIMIT,
        ),
    )

    candidates = cursor.fetchall()

    ranked = []

    for candidate in candidates:

        replacement = candidate["word"]

        if abs(len(word) - len(replacement)) > 2:
            continue

        distance = edit_distance(
            word,
            replacement,
        )

        if distance > 2:
            continue

        ranked.append((
            distance,
            -candidate["frequency"],
            -candidate["score"],
            replacement,
        ))

    if not ranked:
        return None

    ranked.sort()

    return ranked[0][3]


def suggest_query(cursor, query):

    matches = list(
        WORD_PATTERN.finditer(query)
    )

    unique_words = list(dict.fromkeys(
        match.group().lower()
        for match in matches
    ))

    if len(unique_words) > MAX_UNKNOWN_WORDS:
        return None

    replacements = {}

    for word in unique_words:

        replacement = suggest_word(
            cursor,
            word,
        )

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
