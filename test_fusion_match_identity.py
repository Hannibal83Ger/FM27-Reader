import unittest
from datetime import date
from types import SimpleNamespace as N
from fusion_match_identity import compare

class MatchIdentity(unittest.TestCase):
    def setUp(self):
        self.a={'date':'2030-01-01','players':[{'uid':500,'name':'Player','side':'home','slot':0}], 'teams':{'home':{'clubUid':10,'teamUid':10,'goals':2},'away':{'clubUid':20,'teamUid':20,'goals':1}}}
        self.players=[N(uid=499,unique_id=500,name='Player',full_name='Player',common_name=None),N(uid=500,unique_id=501,name='Other',full_name='Other',common_name=None)]
        self.clubs=[N(uid=9,unique_id=10),N(uid=19,unique_id=20)]
        self.fixtures=[N(date='2030-01-01',home_club_uid=9,away_club_uid=19,home_team_id=90,away_team_id=190,competition_id=1,played=True,home_goals=2,away_goals=1)]
    def run_compare(self):return compare(self.a,self.players,self.clubs,self.fixtures,1,'2030-01-02')
    def test_native_domains_not_save_join(self):
        x=self.run_compare();self.assertEqual(x['matched'][0]['save_join_uid'],499);self.assertEqual(x['fixture_status'],'FIXTURE_AND_SCORE_MATCH');self.assertFalse(x['ready_for_automatic_career_merge'])
    def test_name_mismatch(self):
        self.a['players'][0]['name']='Wrong';self.assertEqual(self.run_compare()['unresolved'][0]['reason'],'NAME_MISMATCH')
    def test_duplicate_native(self):
        self.players.append(N(uid=555,unique_id=500,name='Player'));self.assertFalse(self.run_compare()['matched'])
    def test_birth_date_when_present(self):
        self.players[0].birth_date=date(2000,1,1);self.a['players'][0]['date_of_birth']='2000-01-01';self.assertEqual(self.run_compare()['matched'][0]['birth_date_evidence'],'EXACT')
        self.a['players'][0]['date_of_birth']='2000-01-02';self.assertEqual(self.run_compare()['unresolved'][0]['reason'],'BIRTH_DATE_MISMATCH')
    def test_not_played(self):
        self.fixtures[0].played=False;self.assertEqual(self.run_compare()['fixture_status'],'FIXTURE_NOT_PLAYED_IN_SAVE')
    def test_score_and_ambiguous_fixture(self):
        self.fixtures[0].away_goals=0;self.assertEqual(self.run_compare()['fixture_status'],'SCORE_MISMATCH');self.fixtures.append(self.fixtures[0]);self.assertEqual(self.run_compare()['fixture_status'],'MISSING_OR_AMBIGUOUS_FIXTURE')
if __name__=='__main__':unittest.main()
