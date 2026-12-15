"""scguide - the package behind tools/guide.py, SC Guide's one command line (plan T854).

kb/        the extractors: each module turns the game's records into one or more game tables under
           guide/data/game/<channel>/ (kb/common.py holds what they share: the table writer, the
           census, ids, text cleaning, the game-running guard and the lock).

Later stages add the compile, the store and the diff beside kb/. Nothing in this package opens
Data.p4k: tools/guide.py opens the one record source of a run and hands it to every extractor
(plan section 4.3, R-K1).
"""
