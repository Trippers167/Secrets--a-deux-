import unittest, random
from question_bank import CATALOG, MODES, pool, build_deck, replacement, clean_history, localize

class QuestionTests(unittest.TestCase):
    def test_catalog_translated_and_unique(self):
        for mode in MODES:
            cards=pool(mode)
            self.assertGreaterEqual(len(cards),25)
            self.assertEqual(len(cards),len({c["id"] for c in cards}))
        for c in CATALOG:
            self.assertEqual(set(c["languages"]),{"fr","en","es"})
            self.assertTrue(all(len(x["options"])==4 and x["question"] for x in c["languages"].values()))

    def test_three_games_without_repetition(self):
        history=[]
        for _ in range(3):
            deck=build_deck("couple",[history,history],8,random.Random(42))
            ids=[c["id"] for c in deck]
            self.assertEqual(len(ids),len(set(ids)))
            self.assertFalse(set(ids)&set(history))
            history.extend(ids)
        self.assertEqual(len(history),24)

    def test_exhaustion_and_two_players(self):
        cards=pool("friends"); a=[c["id"] for c in cards[:5]]; b=[c["id"] for c in cards[5:10]]
        deck=build_deck("friends",[a,b],8,random.Random(1))
        self.assertFalse(set(c["id"] for c in deck)&set(a+b))
        full=[c["id"] for c in cards]
        fallback=build_deck("friends",[full,full],8,random.Random(1))
        self.assertEqual(len(fallback),8);self.assertEqual(len(set(c["id"] for c in fallback)),8)

    def test_replacement_never_repeats_room_cards(self):
        deck=build_deck("friends",[],8,random.Random(3))
        viewed={deck[0]["id"]}
        for _ in range(8):
            new=replacement("friends",deck,0,[list(viewed)],viewed,random.Random(3))
            self.assertIsNotNone(new)
            self.assertNotIn(new["id"],viewed)
            self.assertNotIn(new["id"],set(c["id"] for c in deck))
            deck[0]=new;viewed.add(new["id"])

    def test_history_untrusted_input(self):
        known=pool("couple")[0]["id"]
        self.assertEqual(clean_history([{},42,"nonexistent",known,known]),[known])
        self.assertEqual(clean_history(None),[])

if __name__=="__main__": unittest.main()
