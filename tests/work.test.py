"""작업 기록의 공개 명령으로 원문·검사·증거 만료를 확인한다."""
import json, os, subprocess, tempfile, unittest
from pathlib import Path
TOOL = Path(__file__).resolve().parents[1] / '.agents/skills/wf-review/work.py'
class WorkTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
  self.root=Path(self.tmp.name); self.repo=self.root/'repo'; self.repo.mkdir()
  for args in [('init','-q'),('config','user.name','test'),('config','user.email','test@invalid')]: self.git(*args)
  (self.repo/'app.txt').write_text('before'); self.git('add','.');self.git('commit','-qm','start')
  self.work=self.root/'work'; self.req=self.root/'request.txt'; self.req.write_bytes('원문 그대로\n후속 줄\n'.encode())
  self.plan=self.root/'plan.json'
  self.data={'targets':[{'name':'app','path':str(self.repo),'base':self.git('rev-parse','HEAD').strip()}], 'requirements':[{'id':'R1','expect':'기대 동작','source':[1],'state':'확정'}], 'checks':[{'id':'C1','target':'app','requirements':['R1'],'argv':['python3','-c','print("ok")']} ]}
 def git(self,*args):return subprocess.check_output(['git',*args],cwd=self.repo,text=True)
 def runwork(self,*args):
  r=subprocess.run(['python3',str(TOOL),*args,str(self.work)],cwd=self.repo,text=True,capture_output=True)
  try: out=json.loads(r.stdout)
  except ValueError: self.fail(r.stderr+r.stdout)
  if 'prompt_file' in out:
   self.required=json.loads((Path(out['kept'])/'pending.json').read_text())['required']
  return r.returncode,out
 def review_answer(self,evidence):
  return json.dumps({'verdict':'OK','conditions':[{'id':rid,'result':'충족','evidence':evidence} for rid in self.required]})
 def record(self):
  self.plan.write_text(json.dumps(self.data)); return self.runwork('record','--request',str(self.req),'--plan',str(self.plan))
 def test_missed_case_reaches_builder_and_reviewer(self):
  self.req.write_text('예약 사이에 10분을 비우고 정확히 10분은 허용한다.')
  self.data['requirements'][0]['expect']=self.req.read_text()
  self.data['checks'][0]['argv']=['python3','check.py']
  product=self.repo/'booking.py'
  product.write_text('def free(h, m): return h*60 + m - (10*60 + 55) >= 10\n')
  check=self.repo/'check.py'
  check.write_text('from booking import free\nassert free(11, 5)\n')
  copy=self.root/'copy';copy.mkdir()
  (copy/'booking.py').write_text(product.read_text().replace('*60','*100'))
  def mutant():
   return subprocess.run(['python3','-B','-c',check.read_text()],cwd=copy,capture_output=True,text=True)
  self.assertEqual(mutant().returncode,0)
  self.record();self.runwork('check')
  rc,first=self.runwork('review');self.assertEqual(rc,0,first)
  evidence='10:55→11:04 거절. 시각을 100진으로 바꾼 사본은 허용하고 기존 검사는 양쪽 모두 통과'
  second='10:55→11:00 거절. 100진 계산 사본은 허용하고 기존 검사는 양쪽 모두 통과'
  answer=self.root/'answer.txt'
  answer.write_text(json.dumps({'verdict':'RETURN','return_reason':'간격 검사 누락',
     'conditions':[{'id':'V1','result':'미충족','missed_check':True,'evidence':evidence},
                   {'id':'V3','result':'미충족','evidence':'OTHER-DEFECT'},
                   {'id':'V4','result':'충족','evidence':'OTHER-PASS'},
                   {'id':'V2','result':'미충족','missed_check':True,'evidence':second}],
     'out_of_scope':['OTHER-POLICY']}))
  rc,result=self.runwork('review','--answer',str(answer))
  self.assertEqual(rc,3,result)
  self.assertIn(evidence,result['reason'])
  self.assertIn(second,result['reason'])
  original=check.read_text()
  for minute in (4,0):
   check.write_text(original+f'assert not free(11, {minute})\n')
   self.assertIn('AssertionError',mutant().stderr)
  check.write_text(original+'assert not free(11, 4)\nassert not free(11, 0)\n')
  self.runwork('check')
  rc,again=self.runwork('review');self.assertEqual(rc,0,again)
  prompt=Path(again['prompt_file']).read_text()
  self.assertIn(evidence,prompt)
  self.assertNotIn('OTHER-DEFECT',prompt)
  self.assertNotIn('OTHER-PASS',prompt)
  self.assertNotIn('OTHER-POLICY',prompt)
  self.assertIn(second,prompt)
  self.assertIn('V1',self.required)
  self.assertIn('V2',self.required)
  answer.write_text(self.review_answer('재검토한 두 조건의 정상 통과와 사본 실패'))
  rc,done=self.runwork('review','--answer',str(answer))
  self.assertEqual((rc,done['completion']),(0,'verified'),done)

 def test_proposal_kept_separate_from_user_turn_and_frozen(self):
  offer=self.root/'offer.txt';offer.write_text('내보내기만 권합니다.\n인쇄는 제외했습니다.')
  reply=self.root/'reply.txt';reply.write_text('추천대로 해주세요.')
  args=['python3',str(TOOL.with_name('verify.py')),'prepare','--request',str(self.req),
        '--request',str(reply),'--output',str(self.req),'--proposal','2='+str(offer)]
  run=subprocess.run(args,cwd=self.repo,text=True,capture_output=True,check=True)
  first=json.loads(run.stdout)
  prompt=Path(first['prompt_file']).read_text()
  self.assertIn(offer.read_text(),prompt)
  self.assertLess(prompt.index('## 사용자 원문 1'),prompt.index(offer.read_text()))
  self.assertLess(prompt.index(offer.read_text()),prompt.index('## 사용자 원문 2'))
  self.assertNotIn('## 사용자 원문 3',prompt)
  self.assertIn(reply.read_text(),prompt)
  offer.write_text('인쇄도 권합니다.')
  self.assertEqual(self.pass_all(first)['completion'],'unverified')
  for bad in [['--proposal','2='+str(offer)],['--proposal','3='+str(offer)],['--proposal','1='+str(offer)]]:
   cmd=args+bad if bad[1].startswith('2=') else args[:-2]+bad
   self.assertNotEqual(subprocess.run(cmd,cwd=self.repo,capture_output=True).returncode,0)
  offer.write_text(' \n')
  self.assertIn('비어 있는 제안',subprocess.run(args,cwd=self.repo,text=True,capture_output=True).stderr)

 def test_review_without_proposal_gets_no_proposal_instruction(self):
  reply=self.root/'reply.txt';reply.write_text('추천대로 해주세요.')
  run=subprocess.run(['python3',str(TOOL.with_name('verify.py')),'prepare','--request',str(self.req),'--request',str(reply),'--output',str(self.req)],
                     cwd=self.repo,text=True,capture_output=True,check=True)
  prompt=Path(json.loads(run.stdout)['prompt_file']).read_text()
  self.assertEqual(prompt.split('## 사용자 원문 2')[0].split('## 사용자 원문 1\n')[1].strip(),self.req.read_text().strip())
  self.assertNotIn('제안 원문',prompt.split('## 필수 조건')[0])

 def test_record_replays_prior_proposal_not_later_file(self):
  self.assertEqual(self.record()[0],0)
  self.req.write_text('그렇게 진행해 주세요.')
  offer=self.root/'offer.txt'
  before='배송만 권합니다.\n선물 포장은 보류합니다.'
  offer.write_text(before)
  observation=self.root/'observation.txt'
  observation.write_text('포장도 느립니다.')
  self.data['requirements'][0]['source']=[1,2]
  self.plan.write_text(json.dumps(self.data))
  rc,r=self.runwork('record','--request',str(self.req),'--evidence',str(observation),'--proposal',str(offer),'--plan',str(self.plan))
  self.assertEqual(rc,0,r)
  offer.write_text('선물 포장도 포함합니다.')
  self.assertEqual(self.runwork('check')[1]['check'],'PASS')
  rc,r=self.runwork('review')
  self.assertEqual(rc,0,r)
  prompt=Path(r['prompt_file']).read_text()
  for line in before.splitlines(): self.assertEqual(prompt.count(line),1)  # 증거 묶음(JSON)에서는 줄바꿈이 바뀌므로 줄마다 센다
  self.assertLess(prompt.index(before),prompt.index('## 사용자 원문 2'))
  self.assertIn(observation.read_text(),prompt)
  self.assertNotIn(observation.read_text(),prompt.split('## 사용자 원문 2')[0])
  self.assertNotIn(offer.read_text(),prompt)
  self.assertNotIn('## 사용자 원문 3',prompt)
  self.assertNotEqual(self.runwork('record','--proposal',str(offer),'--request',str(self.req),'--request',str(self.req))[0],0)
  offer.write_text(' \n')
  sources=len(self.runwork('check')[1].get('sources') or [])
  self.assertNotEqual(self.runwork('record','--proposal',str(offer),'--request',str(self.req))[0],0)
  self.assertEqual(len(self.runwork('check')[1].get('sources') or []),sources)

 def test_no_silent_replacement_of_proposal(self):
  self.assertEqual(self.record()[0],0)
  cmd=['python3',str(TOOL),'record',str(self.work),'--request',str(self.req),
       '--proposal',str(self.req),'--proposal',str(self.plan)]
  self.assertNotEqual(subprocess.run(cmd,cwd=self.repo,capture_output=True).returncode,0)

 def test_identical_replies_do_not_swap_proposals(self):
  args=['python3',str(TOOL.with_name('verify.py')),'prepare','--request',str(self.req)]
  for n,text in enumerate(('모바일만 변경','내보내기도 변경'),2):
   reply=self.root/f'answer{n}';reply.write_text('진행해주세요.')
   proposal=self.root/f'proposal{n}';proposal.write_text(text)
   args.extend(['--request',str(reply),'--proposal',f'{n}={proposal}'])
  r=subprocess.run(args+['--output',str(self.req)],cwd=self.repo,text=True,capture_output=True,check=True)
  prompt=Path(json.loads(r.stdout)['prompt_file']).read_text()
  positions=[prompt.index(word) for word in ('## 사용자 원문 1','모바일만 변경','## 사용자 원문 2','내보내기도 변경','## 사용자 원문 3')]
  self.assertEqual(positions,sorted(positions))
  self.assertEqual(prompt.count('진행해주세요.'),2)

 def test_claimed_pass_cannot_hide_missed_check(self):
  self.record();self.runwork('check')
  self.runwork('review')
  answer=self.root/'answer.txt'
  payload=json.loads(self.review_answer('pass'))
  payload['conditions'][0]['missed_check']=True
  answer.write_text(json.dumps(payload))
  rc,result=self.runwork('review','--answer',str(answer))
  self.assertEqual((rc,result['completion']),(5,'unverified'))

 def prepare_direct(self,output=None):
  tool=str(TOOL.with_name('verify.py'))
  r=subprocess.run(['python3',tool,'prepare','--request',str(self.req),'--output',str(output or self.req)],
                   cwd=self.repo,capture_output=True,text=True,check=True)
  return json.loads(r.stdout)
 def finish_direct(self,review,answer):
  return subprocess.run(['python3',str(TOOL.with_name('verify.py')),'finish','--round',review['kept'],'--check','PASS'],
                        cwd=self.repo,input=json.dumps(answer),capture_output=True,text=True)

 def test_round_folder_given_as_relative_path_is_the_same_round(self):
  review=self.prepare_direct()
  review['kept']=os.path.relpath(review['kept'],Path(self.repo).resolve())
  done=self.finish_direct(review,{'verdict':'OK','conditions':[{'id':'TV1','result':'충족','evidence':'같은 결과'}]})
  self.assertIn('"state": "ok"',done.stdout)

 def test_direct_review_needs_recheck_and_new_request_starts_clean(self):
  first=self.prepare_direct()
  self.assertEqual(self.finish_direct(first,{'verdict':'RETURN','conditions':[
   {'id':'V1','result':'미충족','missed_check':True,'evidence':'reproduce-V1'},
   {'id':'V2','result':'미충족','missed_check':True,'evidence':'reproduce-V2'},
   {'id':'V8','result':'미확인','missed_check':True,'evidence':'UNKNOWN-ONLY'}]}).returncode,3)
  second=self.prepare_direct()
  prompt=Path(second['prompt_file']).read_text()
  self.assertIn('reproduce-V1',prompt)
  self.assertNotIn('UNKNOWN-ONLY',prompt)
  missed=self.finish_direct(second,{'verdict':'OK','conditions':[{'id':rid,'result':'충족','evidence':'pass'} for rid in ('TV1','V1')]})
  self.assertEqual(missed.returncode,5,missed.stdout)
  self.assertIn('V2',json.loads(missed.stdout)['reason'])
  self.req.write_text('새로운 요청')
  fresh=self.prepare_direct()
  self.assertNotIn('reproduce-',Path(fresh['prompt_file']).read_text())
  self.assertEqual(fresh['round'],1)

 def test_repair_before_finish_keeps_recheck_but_not_verdict(self):
  first=self.prepare_direct()
  (self.repo/'test_app.py').write_text('# repaired before finish')
  stale=self.finish_direct(first,{'verdict':'RETURN','conditions':[
      {'id':'V1','result':'미충족','missed_check':True,'evidence':'check-later-record'}]})
  self.assertEqual(stale.returncode,5,stale.stdout)
  self.assertEqual(json.loads(stale.stdout)['completion'],'unverified')
  second=self.prepare_direct()
  self.assertIn('check-later-record',Path(second['prompt_file']).read_text())
  missing=self.finish_direct(second,{'verdict':'OK','conditions':[{'id':'TV1','result':'충족','evidence':'current'}]})
  self.assertEqual(missing.returncode,5,missing.stdout)
  self.assertIn('V1',json.loads(missing.stdout)['reason'])

 def test_changed_review_evidence_does_not_supply_recheck(self):
  output=self.root/'evidence.txt'
  output.write_text('original')
  first=self.prepare_direct(output)
  output.write_text('changed')
  stale=self.finish_direct(first,{'verdict':'RETURN','conditions':[
      {'id':'V1','result':'미충족','missed_check':True,'evidence':'obsolete-case'}]})
  self.assertEqual(stale.returncode,5,stale.stdout)
  second=self.prepare_direct(output)
  self.assertNotIn('obsolete-case',Path(second['prompt_file']).read_text())

 # 반려 이력: 해결되지 않은 문제가 다음 검토에서 잊히지 않는다
 def required_of(self,review):return json.loads((Path(review['kept'])/'pending.json').read_text())['required']
 def pass_all(self,review,only=None):
  r=self.finish_direct(review,{'verdict':'OK','conditions':[{'id':i,'result':'충족','evidence':'재현되지 않음'} for i in only or self.required_of(review)]})
  return json.loads(r.stdout)
 def send_back(self,review,evidence='저장이 두 번 된다',**extra):
  r=self.finish_direct(review,{'verdict':'RETURN','return_reason':'결함','conditions':[{'id':'V1','result':'미충족','evidence':evidence,**extra}]})
  return json.loads(r.stdout)
 def carried(self,review):
  return [i for i in self.required_of(review) if not i.startswith('TV')]

 def test_follow_up_answer_keeps_the_returned_defect(self):
  for grow in ('append','file'):
   with self.subTest(grow):
    self.req.write_text('저장을 고쳐 주세요 '+grow)
    first=self.prepare_direct(); self.assertEqual(self.send_back(first)['state'],'returned')
    follow=self.root/(grow+'.txt'); follow.write_text('네 진행해 주세요')
    if grow=='append': self.req.write_text(self.req.read_text()+'\n네 진행해 주세요'); more=[]
    else: more=['--request',str(follow)]
    r=subprocess.run(['python3',str(TOOL.with_name('verify.py')),'prepare','--request',str(self.req),*more,'--output',str(self.req)],cwd=self.repo,capture_output=True,text=True)
    second=json.loads(r.stdout)
    self.assertEqual(second['round'],1)  # 새 답은 새 검토 횟수로 센다
    self.assertEqual(len(self.carried(second)),1)
    prompt=Path(second['prompt_file']).read_text()
    self.assertNotIn('저장이 두 번 된다',prompt)  # 독립 판정이 먼저다
    listed=next(Path(second['kept']).glob('earlier-findings.json'))
    self.assertIn('저장이 두 번 된다',listed.read_text()); self.assertIn(str(listed),prompt)
    forgot=self.pass_all(second,['TV1'])
    self.assertNotEqual(forgot['completion'],'verified'); self.assertIn(self.carried(second)[0],forgot['reason'])
    third=json.loads(subprocess.run(r.args,cwd=self.repo,capture_output=True,text=True).stdout)
    self.assertEqual(self.pass_all(third)['completion'],'verified')

 def test_removing_the_follow_up_does_not_drop_the_defect(self):
  original=self.req.read_text(); self.req.write_text(original+'네 진행해 주세요\n')
  self.send_back(self.prepare_direct()); self.req.write_text(original)
  self.assertEqual(len(self.carried(self.prepare_direct())),1)

 def test_defect_from_one_of_two_prepared_reviews_blocks_the_other(self):
  first=self.prepare_direct(); second=self.prepare_direct()
  self.send_back(first); result=self.pass_all(second)
  self.assertEqual(result['completion'],'unverified'); self.assertIn('저장이 두 번 된다',result['reason'])

 def test_replaced_preparation_cannot_complete_late(self):
  first=self.prepare_direct(); second=self.prepare_direct()
  self.assertEqual(self.pass_all(first)['completion'],'unverified')
  self.assertEqual(self.pass_all(second)['completion'],'verified')

 def test_old_pass_is_history_after_a_later_return(self):
  first=self.prepare_direct(); self.assertEqual(self.pass_all(first)['completion'],'verified')
  self.assertEqual(self.pass_all(first)['completion'],'verified')
  self.send_back(self.prepare_direct()); again=self.pass_all(first)
  self.assertEqual((again['completion'],again['target_state']),('unverified','ok'))
  self.assertEqual(json.loads((Path(first['kept'])/'result.json').read_text())['completion'],'verified')

 def test_committed_edit_in_review_copy_voids_the_answer(self):
  review=self.prepare_direct(); copy=review['target_dir']
  (Path(copy)/'app.txt').write_text('edited')
  subprocess.run(['git','-c','user.name=x','-c','user.email=x@invalid','commit','-qam','edit'],cwd=copy,check=True)
  self.assertEqual(self.pass_all(review)['completion'],'unverified')

 def test_same_condition_name_does_not_settle_another_defect(self):
  self.send_back(self.prepare_direct(),'첫 문제'); second=self.prepare_direct()
  self.assertNotEqual(self.pass_all(second,['TV1','V1'])['completion'],'verified')

 def test_mixed_missed_check_and_defect_need_separate_answers(self):
  self.finish_direct(self.prepare_direct(),{'verdict':'RETURN','conditions':[
   {'id':'V1','result':'미충족','missed_check':True,'evidence':'검사가 놓친 장면'},
   {'id':'V2','result':'미충족','evidence':'실제 결함'}]})
  second=self.prepare_direct(); prompt=Path(second['prompt_file']).read_text()
  self.assertIn('검사가 놓친 장면',prompt); self.assertNotIn('실제 결함',prompt)
  self.assertEqual(len(self.carried(second)),2)
  self.assertNotEqual(self.pass_all(second,['TV1','V1'])['completion'],'verified')

 def test_reason_only_return_is_also_remembered(self):
  self.finish_direct(self.prepare_direct(),{'verdict':'RETURN','return_reason':'사유만 적은 결함','conditions':[]})
  second=self.prepare_direct(); self.assertEqual(len(self.carried(second)),1)
  self.assertIn('사유만 적은 결함',(Path(second['kept'])/'earlier-findings.json').read_text())

 def test_settled_defect_is_not_asked_again(self):
  self.send_back(self.prepare_direct()); second=self.prepare_direct(); pid=self.carried(second)[0]
  self.finish_direct(second,{'verdict':'RETURN','conditions':[{'id':pid,'result':'충족','evidence':'재현되지 않음'},{'id':'V9','result':'미충족','evidence':'다른 문제'}]})
  self.req.write_text(self.req.read_text()+'네 진행해 주세요\n'); third=self.prepare_direct()
  text=(Path(third['kept'])/'earlier-findings.json').read_text()
  self.assertIn('다른 문제',text); self.assertNotIn('저장이 두 번 된다',text)

 def test_defect_is_kept_when_request_grows_before_the_answer_is_recorded(self):
  first=self.prepare_direct(); self.req.write_text(self.req.read_text()+'네 진행해 주세요\n')
  self.assertEqual(self.send_back(first)['completion'],'unverified')
  self.assertEqual(len(self.carried(self.prepare_direct())),1)

 def test_design_reviews_do_not_use_up_product_reviews(self):
  for _ in range(2): self.send_back(self.prepare_direct())
  (self.repo/'app.txt').write_text('after'); product=self.prepare_direct()
  self.assertEqual(product.get('state'),'ready',product)
  self.assertEqual(self.pass_all(product)['completion'],'verified')

 def test_product_review_limit_still_holds(self):
  (self.repo/'app.txt').write_text('after')
  self.send_back(self.prepare_direct()); self.assertEqual(self.send_back(self.prepare_direct())['state'],'incomplete')
  r=subprocess.run(['python3',str(TOOL.with_name('verify.py')),'prepare','--request',str(self.req)],cwd=self.repo,capture_output=True,text=True)
  self.assertEqual(json.loads(r.stdout)['state'],'incomplete')

 def test_interrupted_preparation_can_be_resumed(self):
  self.prepare_direct(); self.assertEqual(self.pass_all(self.prepare_direct())['completion'],'verified')

 def test_other_work_does_not_receive_the_defect(self):
  self.req.write_text('주문을 고쳐 주세요'); self.send_back(self.prepare_direct())
  for other in ('회원을 고쳐 주세요','주문을 고쳐 주세요. 이번에는 환불입니다'):
   self.req.write_text(other); review=self.prepare_direct()
   self.assertEqual(self.carried(review),[]); self.assertEqual(self.pass_all(review)['completion'],'verified')

 def prepare_files(self,*files):
  asked=[a for f in files for a in ('--request',str(f))]
  r=subprocess.run(['python3',str(TOOL.with_name('verify.py')),'prepare',*asked,'--output',str(self.req)],cwd=self.repo,capture_output=True,text=True,check=True)
  return json.loads(r.stdout)

 def test_restoring_a_missing_request_keeps_the_defect(self):
  words={'a':'저장을 고쳐 주세요','b':'취소도 유지해 주세요','c':'네 진행해 주세요'}
  for n,(before,after) in enumerate(((['a','c'],['a','b','c']),(['b','c'],['a','b','c']),(['a','c'],['a+b+c']),(['a+c'],['a+b+c']),(['c','a'],['a','c']))):
   with self.subTest(before=before,after=after):
    def files(names):
     made=[]
     for name in names:
      f=self.root/f'{n}-{name}.txt'; f.write_text('\n'.join(f'{words[w]} {n}' for w in name.split('+'))+'\n'); made.append(f)
     return made
    self.send_back(self.prepare_files(*files(before)))
    self.assertEqual(len(self.carried(self.prepare_files(*files(after)))),1)

 def test_record_keeps_the_defect_from_any_repository(self):
  web=self.root/'web'; subprocess.run(['git','clone','-q',str(self.repo),str(web)],check=True)
  self.data['targets'].append({'name':'web','path':str(web),'base':self.data['targets'][0]['base']})
  self.work=self.repo/'work'/'x'; self.work.parent.mkdir()
  self.record(); self.runwork('check'); self.runwork('review')
  answer=self.root/'answer.txt'; answer.write_text(json.dumps({'verdict':'RETURN','conditions':[{'id':'V1','result':'미충족','evidence':'저장이 두 번 된다'}]}))
  self.runwork('review','--answer',str(answer)); self.repo=web
  rc,again=self.runwork('review'); self.assertEqual(rc,0,again)
  self.assertEqual(again['round'],2); self.assertIn('P1',self.required)

 def test_work_folder_separates_the_same_words(self):
  folders=[self.repo/'work'/n for n in 'xy']
  for f in folders: f.mkdir(parents=True); (f/'q.txt').write_text('리뷰해 주세요\n')
  self.send_back(self.prepare_files(folders[0]/'q.txt'))
  self.assertEqual(self.carried(self.prepare_files(folders[1]/'q.txt')),[])
  self.assertEqual(len(self.carried(self.prepare_files(folders[0]/'q.txt'))),1)

 def test_moving_the_request_into_a_work_folder_keeps_the_defect(self):
  self.send_back(self.prepare_direct()); folder=self.repo/'work'/'x'; folder.mkdir(parents=True)
  (folder/'q.txt').write_text(self.req.read_text())
  self.assertEqual(len(self.carried(self.prepare_files(folder/'q.txt'))),1)

 def test_answer_on_an_older_product_cannot_settle_the_defect(self):
  self.send_back(self.prepare_direct()); review=self.prepare_direct()
  (self.repo/'app.txt').write_text('changed during review'); self.pass_all(review)
  self.req.write_text(self.req.read_text()+'다시 봐 주세요\n')
  self.assertEqual(len(self.carried(self.prepare_direct())),1)

 def test_answer_from_an_edited_copy_cannot_settle_the_defect(self):
  self.send_back(self.prepare_direct()); review=self.prepare_direct()
  (Path(review['target_dir'])/'app.txt').write_text('edited'); self.pass_all(review)
  self.req.write_text(self.req.read_text()+'다시 봐 주세요\n')
  self.assertEqual(len(self.carried(self.prepare_direct())),1)

 def test_defect_is_not_settled_without_evidence(self):
  self.send_back(self.prepare_direct()); review=self.prepare_direct(); pid=self.carried(review)[0]
  self.finish_direct(review,{'verdict':'OK','conditions':[{'id':i,'result':'충족','evidence':'' if i==pid else '확인'} for i in self.required_of(review)]})
  self.req.write_text(self.req.read_text()+'네\n')
  self.assertEqual(len(self.carried(self.prepare_direct())),1)

 def test_first_product_return_after_design_reviews_can_be_reviewed_again(self):
  for change in ('app.txt','new.txt'):
   with self.subTest(change):
    self.req.write_text('저장을 고쳐 주세요 '+change)
    for _ in range(2): self.send_back(self.prepare_direct())
    (self.repo/change).write_text('after'); review=self.prepare_direct()
    self.assertEqual(review['state'],'ready')
    self.assertEqual(self.send_back(review)['state'],'returned')
    self.git('checkout','-q','app.txt'); (self.repo/'new.txt').unlink(missing_ok=True)

 def test_edit_in_the_second_target_copy_voids_the_answer(self):
  web=self.root/'web'; subprocess.run(['git','clone','-q',str(self.repo),str(web)],check=True)
  self.data['targets'].append({'name':'web','path':str(web),'base':self.data['targets'][0]['base']})
  self.record(); self.runwork('check'); review=self.runwork('review')[1]
  copies=[p for p in Path(review['kept']).rglob('app.txt') if 'web' in p.relative_to(review['kept']).parts and 'target' in p.relative_to(review['kept']).parts]
  self.assertEqual(len(copies),1,copies); copies[0].write_text('edited')
  answer=self.root/'answer.txt'; answer.write_text(self.review_answer('확인'))
  self.assertEqual(self.runwork('review','--answer',str(answer))[1]['completion'],'unverified')

 def test_same_words_on_a_later_commit_are_other_work(self):
  self.req.write_text('리뷰해 주세요'); self.send_back(self.prepare_direct())
  self.git('commit','--allow-empty','-qm','다른 업무')
  self.assertEqual(self.carried(self.prepare_direct()),[])

 def test_replaced_preparation_cannot_settle_the_defect(self):
  for order in ('late','early'):
   with self.subTest(order):
    self.req.write_text('저장을 고쳐 주세요 '+order); self.send_back(self.prepare_direct())
    self.req.write_text(self.req.read_text()+'\n네 진행해 주세요')
    old=self.prepare_direct(); latest=self.prepare_direct(); pid=self.carried(latest)[0]
    still=lambda:self.finish_direct(latest,{'verdict':'RETURN','conditions':[{'id':pid,'result':'미충족','evidence':'그대로다'}]})
    if order=='late': still(); self.pass_all(old)
    else: self.pass_all(old); still()
    self.req.write_text(self.req.read_text()+'\n다시 봐 주세요')
    self.assertEqual(len(self.carried(self.prepare_direct())),1)

 def test_late_failure_reopens_a_settled_defect(self):
  self.send_back(self.prepare_direct()); self.req.write_text(self.req.read_text()+'네 진행해 주세요\n')
  old=self.prepare_direct(); latest=self.prepare_direct(); pid=self.carried(old)[0]
  self.assertEqual(self.pass_all(latest)['completion'],'verified')
  self.finish_direct(old,{'verdict':'RETURN','conditions':[{'id':pid,'result':'미충족','evidence':'다시 나타난다'}]})
  self.assertEqual(self.pass_all(latest)['completion'],'unverified')

 def test_every_condition_that_caused_a_return_is_remembered(self):
  self.finish_direct(self.prepare_direct(),{'verdict':'RETURN','conditions':[
   {'id':'V1','result':'미충족','evidence':'문제 하나'},{'id':'V2','result':'FAIL','evidence':'문제 둘'},{'id':'V3','evidence':'문제 셋'}]})
  second=self.prepare_direct(); self.assertEqual(len(self.carried(second)),3)
  self.assertIn('문제 둘',(Path(second['kept'])/'earlier-findings.json').read_text())

 def test_defect_is_kept_when_the_reviewer_edited_the_copy(self):
  review=self.prepare_direct(); (Path(review['target_dir'])/'app.txt').write_text('edited')
  self.assertEqual(self.send_back(review)['state'],'unverified')
  self.assertEqual(len(self.carried(self.prepare_direct())),1)

 def test_adding_a_target_to_the_record_keeps_the_defect(self):
  self.record(); self.runwork('check'); self.runwork('review')
  answer=self.root/'answer.txt'; answer.write_text(json.dumps({'verdict':'RETURN','conditions':[{'id':'V1','result':'미충족','evidence':'저장이 두 번 된다'}]}))
  self.runwork('review','--answer',str(answer))
  web=self.root/'web'; web.mkdir()
  for args in (['init','-q'],['-c','user.name=t','-c','user.email=t@invalid','commit','--allow-empty','-qm','start']): subprocess.run(['git',*args],cwd=web,check=True)
  base=subprocess.check_output(['git','rev-parse','HEAD'],cwd=web,text=True).strip()
  self.data['targets'].append({'name':'web','path':str(web),'base':base}); self.data['requirements'][0]['source']=[1,2]
  self.req.write_text('web도 같이 진행해 주세요'); rc,r=self.record(); self.assertEqual(rc,0,r)
  self.runwork('check'); rc,again=self.runwork('review'); self.assertEqual(rc,0,again)
  self.assertIn('P1',self.required)
  answer.write_text(json.dumps({'verdict':'OK','conditions':[{'id':i,'result':'충족','evidence':'확인'} for i in self.required if i!='P1']}))
  self.assertNotEqual(self.runwork('review','--answer',str(answer))[1]['completion'],'verified')

 def test_simultaneous_answers_keep_both_defects(self):
  reviews=[self.prepare_direct() for _ in range(6)]; tool=str(TOOL.with_name('verify.py'))
  running=[]
  for n,review in enumerate(reviews):
   p=subprocess.Popen(['python3',tool,'finish','--round',review['kept'],'--check','PASS'],cwd=self.repo,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,text=True)
   p.stdin.write(json.dumps({'verdict':'RETURN','conditions':[{'id':'V1','result':'미충족','evidence':f'문제 {n}'}]})); running.append(p)
  for p in running: p.stdin.close()
  for p in running: p.wait()
  self.req.write_text(self.req.read_text()+'네 진행해 주세요\n')
  self.assertEqual(len(self.carried(self.prepare_direct())),6)

 def test_record_and_check(self):
  rc,r=self.record();self.assertEqual(rc,0);self.assertEqual((self.work/'sources/0001.txt').read_bytes(),self.req.read_bytes())
  rc,r=self.runwork('check');self.assertEqual(r['check'],'PASS');self.assertEqual(r['completion'],'review-missing');self.assertNotEqual(rc,0)
 def test_review_does_not_depend_on_cli_output_format(self):
  self.record();self.runwork('check')
  # A CLI may add a human-facing notice after its JSON. Internal review must
  # consume the structured result, not capture and parse that CLI output.
  runner='''import sys
sys.path.insert(0, sys.argv[1])
import work
prepare = work.verify.prepare
cli = work.verify.cli
def decorated(function):
 def call(*args, **kwargs):
  code = function(*args, **kwargs)
  print("CLI presentation changed")
  return code
 return call
work.verify.prepare = decorated(prepare)
work.verify.cli = decorated(cli)
sys.argv = ["work.py", "review", *sys.argv[2:]]
sys.exit(work.main())
'''
  def review(*args):
   run=subprocess.run(['python3','-c',runner,str(TOOL.parent),*args,str(self.work)],cwd=self.repo,text=True,capture_output=True)
   return run.returncode,json.loads(run.stdout)
  rc,prepared=review();self.assertEqual(rc,0,prepared)
  pending=json.loads((Path(prepared['kept'])/'pending.json').read_text());self.required=pending['required']
  answer=self.root/'answer.txt';answer.write_text(self.review_answer('structured review result'))
  rc,result=review('--answer',str(answer));self.assertEqual(rc,0,result)
  self.assertEqual(result['completion'],'verified')
 def test_target_name_agrees_with_direct_map_review(self):
  self.data['targets'][0]['name']='payment.api';self.data['checks'][0]['target']='payment.api'
  mapfile=self.repo/'map.md'
  mapfile.write_text('## 맥락\n\n| 대상 | 경로 | 기준 커밋 |\n| --- | --- | --- |\n'
                     f'| payment.api | {self.repo} | HEAD |\n\n## 기준\n요청 원문: keep behavior\n')
  direct=subprocess.run(['python3',str(TOOL.with_name('verify.py')),'prepare','--map',str(mapfile),'--output',str(self.req)],cwd=self.repo,text=True,capture_output=True)
  self.assertEqual(direct.returncode,0,direct.stderr+direct.stdout)
  rc,recorded=self.record();self.assertEqual(rc,0,recorded)
  self.runwork('check');rc,prepared=self.runwork('review');self.assertEqual(rc,0,prepared)
  self.assertTrue((Path(prepared['target_dir'])/'payment.api').is_dir())
 def test_failure(self):
  self.data['checks'][0]['argv']=['python3','-c','raise SystemExit(1)'];self.record()
  rc,r=self.runwork('check');self.assertEqual(r['completion'],'check-failed')
 def test_missing_coverage(self):
  self.data['checks']=[];self.record();rc,r=self.runwork('check');self.assertEqual(r['completion'],'unverified')
 def test_waiting_never_executes(self):
  self.data['requirements'][0]['state']='미정';self.data['checks'][0]['argv']=['python3','-c','open("unexpected","w").write("bad")'];self.record()
  rc,r=self.runwork('check');self.assertEqual(r['completion'],'waiting-user');self.assertFalse((self.repo/'unexpected').exists())
 def test_source_tamper(self):
  self.record();(self.work/'sources/0001.txt').write_text('changed');rc,r=self.runwork('check');self.assertEqual(r['completion'],'unverified')
 def test_check_mutation(self):
  self.data['checks'][0]['argv']=['python3','-c','open("app.txt","w").write("changed")'];self.record()
  rc,r=self.runwork('check');self.assertEqual(r['completion'],'unverified')
 def test_unknown_source_rejected(self):
  self.data['requirements'][0]['source']=[99];rc,r=self.record();self.assertNotEqual(rc,0)
 def test_timeout(self):
  self.data['checks'][0].update(argv=['python3','-c','import time;time.sleep(5)'],timeout=0.05);self.record()
  rc,r=self.runwork('check');self.assertEqual(r['completion'],'unverified')
 def test_review_and_stale_evidence(self):
  self.record();(self.repo/'app.txt').write_text('after');self.runwork('check')
  rc,r=self.runwork('review');self.assertEqual(rc,0,r)
  self.assertIn('ok',Path(r['prompt_file']).read_text())
  answer=self.root/'answer.txt';answer.write_text(self.review_answer('원문과 실행 대조'))
  rc,r=self.runwork('review','--answer',str(answer));self.assertEqual(r['completion'],'verified',r)
  (self.repo/'app.txt').write_text('later')
  rc,r=self.runwork('review','--answer',str(answer));self.assertEqual(r['completion'],'unverified')
 def test_followup_invalidates_check(self):
  self.record();self.runwork('check');self.req.write_text('후속 답')
  self.runwork('record','--request',str(self.req));rc,r=self.runwork('review');self.assertEqual(r['completion'],'unverified')
 def test_new_check_requires_new_review(self):
  self.record();(self.repo/'app.txt').write_text('after');self.runwork('check');self.runwork('review');self.runwork('check')
  answer=self.root/'answer.txt';answer.write_text(self.review_answer('검토'))
  rc,r=self.runwork('review','--answer',str(answer));self.assertEqual(r['completion'],'unverified',r)
 def test_review_output_is_frozen(self):
  self.data['checks'][0]['argv']=['python3','-c','print("UNIQUE_" + "EXECUTION_PROOF")'];self.record();(self.repo/'app.txt').write_text('after');self.runwork('check')
  rc,r=self.runwork('review');self.assertEqual(rc,0,r)
  self.assertIn('UNIQUE_EXECUTION_PROOF',Path(r['prompt_file']).read_text())
 def test_large_review_keeps_complete_diff_and_expires_if_attachment_changes(self):
  self.record()
  (self.repo/'app.txt').write_text('실제 변경\n' * 10000 + 'LAST_CHANGE_MARKER\n')
  self.runwork('check')
  rc,r=self.runwork('review');self.assertEqual(rc,0,r)
  pending=json.loads((Path(r['kept'])/'pending.json').read_text())
  attachments=[f for f in pending['inputs']['files'] if f['role']=='diff']
  self.assertEqual(len(attachments),1)
  attachment=Path(attachments[0]['path'])
  self.assertIn('LAST_CHANGE_MARKER',attachment.read_text())
  self.assertIn(str(attachment),Path(r['prompt_file']).read_text())
  answer=self.root/'answer.txt';answer.write_text(self.review_answer('전체 변경 파일의 마지막 변경까지 대조'))
  rc,r=self.runwork('review','--answer',str(answer));self.assertEqual(r['completion'],'verified',r)
  attachment.write_text('검토한 변경의 일부를 제거')
  rc,r=self.runwork('review','--answer',str(answer));self.assertEqual(r['completion'],'unverified',r)
 def test_missing_attachment_can_be_corrected_and_retried(self):
  self.record();extra=self.root/'extra.txt';extra.write_text('evidence')
  rc,r=self.runwork('record','--evidence',str(extra),'--evidence',str(self.root/'missing'))
  self.assertNotEqual(rc,0)
  self.assertFalse((self.work/'evidence/0001.txt').exists())
  rc,r=self.runwork('record','--evidence',str(extra));self.assertEqual(rc,0,r)
 def test_review_keeps_failed_run_criteria_and_supplement(self):
  self.data['checks'][0]['argv']=['python3','-c','print("BEFORE_FAILURE");raise SystemExit(1)'];self.record();self.runwork('check')
  self.data['checks'][0]['argv']=['python3','-c','print("AFTER_SUCCESS")'];self.plan.write_text(json.dumps(self.data))
  self.runwork('record','--plan',str(self.plan))
  extra=self.root/'extra.txt';extra.write_bytes(b'INDEPENDENT_OBSERVATION\r\n')
  rc,r=self.runwork('record','--evidence',str(extra));self.assertEqual(rc,0,r)
  self.runwork('check');rc,r=self.runwork('review');self.assertEqual(rc,0,r)
  prompt=Path(r['prompt_file']).read_text()
  for marker in ['BEFORE_FAILURE','AFTER_SUCCESS','INDEPENDENT_OBSERVATION','raise SystemExit(1)']:
   self.assertIn(marker,prompt)
  self.assertEqual((self.work/'evidence/0001.txt').read_bytes(),extra.read_bytes())
  answer=self.root/'answer.txt';answer.write_text(self.review_answer('과거 실패와 현재 성공을 별도로 대조'))
  rc,r=self.runwork('review','--answer',str(answer));self.assertEqual(r['completion'],'verified',r)
  (self.work/'evidence/0001.txt').write_text('changed')
  rc,r=self.runwork('review','--answer',str(answer));self.assertEqual(r['completion'],'unverified',r)
 def test_historical_log_tamper_blocks_review_and_finish(self):
  self.record();self.runwork('check')
  first=json.loads((self.work/'journal.jsonl').read_text().splitlines()[-1])
  self.runwork('check');rc,r=self.runwork('review');self.assertEqual(rc,0,r)
  answer=self.root/'answer.txt';answer.write_text(self.review_answer('전후 근거 대조'))
  kept=r['kept']
  Path(first['results'][0]['output']).write_text('changed')
  direct=subprocess.run(['python3',str(TOOL.with_name('verify.py')),'finish','--round',kept,'--check','PASS'],cwd=self.repo,input=answer.read_text(),text=True,capture_output=True)
  self.assertEqual(json.loads(direct.stdout)['completion'],'unverified')
  for args in [('review',),('review','--answer',str(answer))]:
   rc,r=self.runwork(*args);self.assertEqual(r['completion'],'unverified',r)
 def test_single_target_uses_its_own_review_rules(self):
  (self.repo/'AGENTS.md').write_text('대상 고정 규칙')
  rules=self.repo/'.agents/skills/wf-review/SKILL.md';rules.parent.mkdir(parents=True);rules.write_text('대상 검토자 기준')
  self.record();self.runwork('check');rc,r=self.runwork('review');self.assertEqual(rc,0,r)
  frozen=Path(r['target_dir'])/'app'
  prompt=Path(r['prompt_file']).read_text()
  self.assertIn(str(frozen/'AGENTS.md'),prompt)
  self.assertIn(str(frozen/'.agents/skills/wf-review/SKILL.md'),prompt)
  self.assertNotIn('여러 저장소 작업이다',prompt)
  self.assertNotIn('그 폴더의 것을 쓰지 않는다',prompt)
  direct=subprocess.run(['python3',str(TOOL.with_name('verify.py')),'prepare','--request',str(self.req),'--output',str(self.req)],cwd=self.repo,text=True,capture_output=True)
  self.assertEqual(direct.returncode,0,direct.stderr+direct.stdout)
  prepared=json.loads(direct.stdout);direct_prompt=Path(prepared['prompt_file']).read_text()
  self.assertIn(str(Path(prepared['target_dir'])/'.agents/skills/wf-review/SKILL.md'),direct_prompt)
  self.assertIn('단일 저장소 작업이다',direct_prompt)
 def test_target_review_cannot_be_omitted_or_failed(self):
  self.record();self.runwork('check');rc,r=self.runwork('review');self.assertEqual(rc,0,r)
  pending=json.loads((Path(r['kept'])/'pending.json').read_text())
  internal=set(pending['required'])-{'R1'}
  self.assertEqual(len(internal),1)
  answer=self.root/'answer.txt'
  answer.write_text(json.dumps({'verdict':'OK','conditions':[{'id':'R1','result':'충족','evidence':'요청 결과 확인'}]}))
  rc,result=self.runwork('review','--answer',str(answer));self.assertEqual(result['completion'],'unverified')
  for state in ['미확인','미충족']:
   conditions=[{'id':'R1','result':'충족','evidence':'요청 결과 확인'}]+[{'id':rid,'result':state,'evidence':'대상 필수 검토 누락 또는 실패'} for rid in internal]
   answer.write_text(json.dumps({'verdict':'OK','conditions':conditions}))
   rc,result=self.runwork('review','--answer',str(answer));self.assertNotEqual(result['completion'],'verified')
 def test_optional_review(self):
  self.data['review_required']=False;self.record();rc,r=self.runwork('check');self.assertEqual(r['completion'],'verified')
 def test_home_two_targets_keep_pins_and_expire_together(self):
  import shutil
  second=self.root/'second';shutil.copytree(self.repo,second)
  for root,version in [(self.repo,'team-v1'),(second,'team-v2')]:
   (root/'.agents').mkdir();(root/'.agents/agent-workflow-kit.version').write_text(version)
   (root/'AGENTS.md').write_text('프로젝트 규칙 '+version)
   rules=root/'.agents/skills/wf-review/SKILL.md';rules.parent.mkdir(parents=True);rules.write_text('검토 기준 '+version)
  self.data['targets'].append({'name':'other','path':str(second),'base':self.data['targets'][0]['base']})
  self.data['checks'].append({'id':'C2','target':'other','requirements':['R1'],'argv':['python3','-c','print("other")']})
  self.record();(second/'app.txt').write_text('after');self.runwork('check');rc,r=self.runwork('review');self.assertEqual(rc,0,r)
  prompt=Path(r['prompt_file']).read_text();self.assertIn('other',prompt);self.assertIn('+after',prompt)
  for name in ['app','other']:
   self.assertIn(str(Path(r['target_dir'])/name/'.agents/skills/wf-review/SKILL.md'),prompt)
  self.assertEqual(set(self.required),{'R1','TV1','TV2'})
  self.assertEqual((self.repo/'.agents/agent-workflow-kit.version').read_text(),'team-v1')
  self.assertEqual((second/'.agents/agent-workflow-kit.version').read_text(),'team-v2')
  (second/'app.txt').write_text('later');rc,r=self.runwork('review');self.assertEqual(r['completion'],'unverified')
 def test_ignored_pinned_rules_are_frozen_and_used(self):
  (self.repo/'.gitignore').write_text('.agents/\n')
  rules=self.repo/'.agents/skills/wf-review/SKILL.md';rules.parent.mkdir(parents=True);rules.write_text('별도 역할의 검토가 필수')
  (self.repo/'.agents/agent-workflow-kit.version').write_text('team-old')
  self.record();self.runwork('check');rc,r=self.runwork('review');self.assertEqual(rc,0,r)
  frozen=Path(r['target_dir'])/'app'
  self.assertEqual((frozen/'.agents/agent-workflow-kit.version').read_text(),'team-old')
  self.assertEqual((frozen/'.agents/skills/wf-review/SKILL.md').read_text(),rules.read_text())
  prompt=Path(r['prompt_file']).read_text()
  self.assertIn(str(frozen/'.agents/skills/wf-review/SKILL.md'),prompt)
  self.assertNotIn('설치 키트가 없으면',prompt)
 def test_pinned_v6_target_uses_the_file_that_owns_its_reviewer_rules(self):
  # v6까지는 검토자 기준이 wf-verify 에 있었고, v6에는 그 절이 없는 wf-review 도 함께 있다.
  (self.repo/'.gitignore').write_text('.agents/\n')
  for role,text in [('wf-verify','## 검토자 기준\n고정판 기준'),('wf-review','검토 요청을 받는 역할')]:
   f=self.repo/'.agents/skills'/role/'SKILL.md';f.parent.mkdir(parents=True);f.write_text(text)
  (self.repo/'.agents/agent-workflow-kit.version').write_text('team-v6')
  self.record();self.runwork('check');rc,r=self.runwork('review');self.assertEqual(rc,0,r)
  frozen=Path(r['target_dir'])/'app/.agents/skills'
  prompt=Path(r['prompt_file']).read_text()
  self.assertIn(str(frozen/'wf-verify/SKILL.md')+' 「검토자 기준」',prompt)
  self.assertNotIn(str(frozen/'wf-review/SKILL.md'),prompt)
  self.assertIn('고정판 기준',(frozen/'wf-verify/SKILL.md').read_text())
  (self.repo/'.agents/skills/wf-verify/SKILL.md').write_text('## 검토자 기준\n바뀐 기준')
  answer=self.root/'answer.txt';answer.write_text(self.review_answer('변경 전 기준으로 대조'))
  rc,result=self.runwork('review','--answer',str(answer));self.assertEqual(result['completion'],'unverified')
 def test_linked_rule_directory_is_frozen_without_writing_source(self):
  outside=self.root/'shared-rules';rules=outside/'skills/wf-review/SKILL.md';rules.parent.mkdir(parents=True)
  rules.write_text('共有 검토 기준');(outside/'agent-workflow-kit.version').write_text('team-shared')
  (self.repo/'.agents').symlink_to(outside,target_is_directory=True)
  self.record();self.runwork('check');rc,r=self.runwork('review');self.assertEqual(rc,0,r)
  frozen=Path(r['target_dir'])/'app/.agents'
  self.assertFalse(frozen.is_symlink())
  self.assertEqual((frozen/'skills/wf-review/SKILL.md').read_text(),rules.read_text())
  (frozen/'skills/wf-review/SKILL.md').write_text('검토 사본만 변경')
  self.assertEqual(rules.read_text(),'共有 검토 기준')
 def test_direct_review_also_requires_internal_review(self):
  prepared=subprocess.run(['python3',str(TOOL.with_name('verify.py')),'prepare','--request',str(self.req),'--output',str(self.req)],cwd=self.repo,text=True,capture_output=True)
  self.assertEqual(prepared.returncode,0,prepared.stderr+prepared.stdout)
  r=json.loads(prepared.stdout);pending=json.loads((Path(r['kept'])/'pending.json').read_text())
  self.assertIn('TV1',pending['required'])
  answer=json.dumps({'verdict':'OK','conditions':[{'id':'R1','result':'충족','evidence':'요청 결과만 확인'}]})
  finish=subprocess.run(['python3',str(TOOL.with_name('verify.py')),'finish','--round',r['kept'],'--check','PASS'],cwd=self.repo,input=answer,text=True,capture_output=True)
  self.assertEqual(json.loads(finish.stdout)['completion'],'unverified')
 def test_pinned_review_rules_change_expires_evidence(self):
  rules=self.repo/'.agents/skills/wf-review/SKILL.md';rules.parent.mkdir(parents=True)
  rules.write_text('현재 대상 검토 기준');(self.repo/'.agents/agent-workflow-kit.version').write_text('team-v1')
  self.record();self.runwork('check');rc,r=self.runwork('review');self.assertEqual(rc,0,r)
  rules.write_text('바뀐 대상 검토 기준')
  answer=self.root/'answer.txt';answer.write_text(self.review_answer('변경 전 기준으로 대조'))
  rc,result=self.runwork('review','--answer',str(answer));self.assertEqual(result['completion'],'unverified')
 def test_review_requirements_do_not_depend_on_markdown_table_syntax(self):
  self.data['requirements'][0]['expect']='이름 A | B를 그대로 보존\n두 번째 줄도 보존'
  self.record();(self.repo/'app.txt').write_text('after');self.runwork('check')
  rc,r=self.runwork('review');self.assertEqual(rc,0,r)
  pending=json.loads((Path(r['kept'])/'pending.json').read_text())
  self.assertEqual(pending['required'],['R1','TV1'])
  self.assertFalse(any(f['role']=='map' for f in pending['inputs']['files']))
  prompt=Path(r['prompt_file']).read_text()
  self.assertIn('이름 A | B를 그대로 보존',prompt)
  # 읽기용 지도를 고쳐도 현재 검토가 받은 원문·요구·검사 근거는 바뀌지 않는다.
  (self.work/'work.md').write_text('읽기용 지도 레이아웃 변경')
  answer=self.root/'answer.txt';answer.write_text(self.review_answer('원문 대조'))
  rc,r=self.runwork('review','--answer',str(answer));self.assertEqual(r['completion'],'verified',r)
 def test_pending_question_survives_plan_replacement(self):
  self.data['requirements'].append({'id':'Q1','expect':'기존 인쇄명 유지 또는 갱신','source':[1],'state':'미정'});self.record()
  self.data['requirements'].pop();self.plan.write_text(json.dumps(self.data))
  rc,r=self.runwork('record','--plan',str(self.plan));self.assertNotEqual(rc,0,r)
  rc,r=self.runwork('check');self.assertEqual(r['completion'],'waiting-user')
 def test_pending_choice_cannot_close_with_same_source(self):
  self.data['requirements'][0]['state']='미정';self.record()
  self.data['requirements'][0]['state']='확정';self.plan.write_text(json.dumps(self.data))
  rc,r=self.runwork('record','--plan',str(self.plan));self.assertNotEqual(rc,0,r)
  # 같은 원문을 다시 붙여 번호만 늘려도 답이 생긴 것은 아니다.
  rc,r=self.runwork('record','--request',str(self.req),'--plan',str(self.plan));self.assertNotEqual(rc,0,r)
 def test_reply_resolves_pending_without_second_approval(self):
  self.data['requirements'][0]['state']='미정';self.record()
  self.req.write_text('기존 인쇄 이름을 유지해 주세요.')
  self.data['requirements'][0].update(state='확정',source=[2],expect='기존 인쇄 이름 유지')
  self.data['review_required']=False
  rc,r=self.record();self.assertEqual(rc,0,r)
  rc,r=self.runwork('check');self.assertEqual(r['completion'],'verified',r)
 def test_new_pending_question_expires_old_check_and_review(self):
  self.record();self.runwork('check')
  self.data['requirements'].append({'id':'Q1','expect':'기존 인쇄명 처리','source':[1],'state':'미정'})
  rc,r=self.record();self.assertEqual(rc,0,r)
  rc,r=self.runwork('review');self.assertEqual(r['completion'],'unverified',r)
 def test_identical_user_replies_to_different_questions_are_distinct(self):
  self.data['requirements'][0]['state']='미정';self.record()
  self.req.write_text('추천대로 해주세요')
  self.data['requirements'][0].update(state='확정',source=[2]);self.record()
  self.data['requirements'].append({'id':'Q1','expect':'다음 선택','source':[1],'state':'미정'});self.plan.write_text(json.dumps(self.data));self.runwork('record','--plan',str(self.plan))
  self.data['requirements'][-1].update(expect='추천한 다음 결과',source=[3],state='확정')
  self.plan.write_text(json.dumps(self.data))
  rc,r=self.runwork('record','--request',str(self.req),'--reply-to','Q1','--plan',str(self.plan))
  self.assertEqual(rc,0,r)
 def test_reopened_choice_needs_its_actual_answer(self):
  req=self.data['requirements'][0]
  req.update(state='미정',expect='재발급 시 만료일')
  self.assertEqual(self.record()[0],0)
  self.req.write_text('기존 만료일을 유지한다.')
  req.update(state='확정',source=[1,2],operation='재발급',expect=self.req.read_text(),
             basis={'kind':'답','quote':self.req.read_text()},answer_turn=2)
  self.assertEqual(self.record()[0],0)
  req['state']='미정'
  self.plan.write_text(json.dumps(self.data))
  self.assertEqual(self.runwork('record','--plan',str(self.plan))[0],0)
  # 출처 목록에는 새 답이 있지만 실제 결정의 근거는 지난 답을 가리킨다.
  self.req.write_text('재발급일부터 다시 계산한다.')
  req.update(state='확정',source=[1,2,3])
  rc,r=self.record();self.assertNotEqual(rc,0,r)
  req.update(answer_turn=3,expect=self.req.read_text(),basis={'kind':'답','quote':self.req.read_text()})
  self.assertEqual(self.record()[0],0)

 def test_reply_for_one_choice_does_not_approve_another(self):
  req=self.data['requirements'][0]
  req.update(state='미정',expect='기존 발급분')
  other=dict(req,id='Q2',expect='신규 발급분')
  self.data['requirements'].append(other)
  self.assertEqual(self.record()[0],0)
  self.req.write_text('기존 발급분은 유지')
  for item in [req,other]:item.update(state='확정',source=[1,2])
  self.plan.write_text(json.dumps(self.data))
  rc,r=self.runwork('record','--request',str(self.req),'--reply-to','R1','--plan',str(self.plan))
  self.assertNotEqual(rc,0,r)
  other.update(state='미정',source=[1])
  self.plan.write_text(json.dumps(self.data))
  self.assertEqual(self.runwork('record','--request',str(self.req),'--reply-to','R1','--plan',str(self.plan))[0],0)

 def test_one_reply_resolves_every_named_choice(self):
  req=self.data['requirements'][0]
  req.update(state='미정',expect='기존 발급분')
  other=dict(req,id='Q2',expect='신규 발급분')
  self.data['requirements'].append(other)
  self.assertEqual(self.record()[0],0)
  self.req.write_text('둘 다 유지')
  for item in [req,other]:item.update(state='확정',source=[1,2])
  self.plan.write_text(json.dumps(self.data))
  rc,r=self.runwork('record','--request',str(self.req),'--reply-to','R1','--reply-to','Q2','--plan',str(self.plan))
  self.assertEqual(rc,0,r)

 def test_repeated_answer_must_name_its_question(self):
  first=self.data['requirements'][0]
  first.update(state='미정',expect='기존 인쇄명');self.assertEqual(self.record()[0],0)
  self.req.write_text('추천대로 해주세요')
  first.update(state='확정',source=[1,2]);self.assertEqual(self.record()[0],0)
  second=dict(first,id='Q2',expect='발급일',source=[1],state='미정')
  self.data['requirements'].append(second);self.plan.write_text(json.dumps(self.data))
  self.assertEqual(self.runwork('record','--plan',str(self.plan))[0],0)
  # 같은 문장은 다시 붙인 옛 답일 수도 있다. 어느 질문의 답인지 밝혀야 새 답으로 센다.
  second.update(state='확정',source=[1,3])
  rc,r=self.record();self.assertNotEqual(rc,0,r)
  rc,r=self.runwork('record','--request',str(self.req),'--reply-to','Q2','--plan',str(self.plan))
  self.assertEqual(rc,0,r)

 def test_old_reply_cannot_resolve_reopened_question(self):
  self.data['requirements'][0]['state']='미정';self.record()
  self.req.write_text('추천대로 해주세요')
  self.data['requirements'][0].update(state='확정',source=[2]);self.plan.write_text(json.dumps(self.data))
  rc,r=self.runwork('record','--request',str(self.req),'--reply-to','R1','--plan',str(self.plan));self.assertEqual(rc,0,r)
  self.data['requirements'][0]['state']='미정';self.plan.write_text(json.dumps(self.data))
  rc,r=self.runwork('record','--plan',str(self.plan));self.assertEqual(rc,0,r)
  self.data['requirements'][0]['state']='확정';self.plan.write_text(json.dumps(self.data))
  rc,r=self.runwork('record','--plan',str(self.plan));self.assertNotEqual(rc,0,r)
  self.data['requirements'][0]['source']=[3];self.plan.write_text(json.dumps(self.data))
  # 재결정도 앞선 답을 이력에서 추측하지 않고 현재 출처에 함께 남긴다.
  self.assertNotEqual(self.runwork('record','--request',str(self.req),'--reply-to','R1','--plan',str(self.plan))[0],0)
  self.data['requirements'][0]['source']=[2,3];self.plan.write_text(json.dumps(self.data))
  rc,r=self.runwork('record','--request',str(self.req),'--reply-to','R1','--plan',str(self.plan));self.assertEqual(rc,0,r)
 def test_reused_review_for_other_plan_cannot_resolve_question(self):
  self.data['requirements'][0]['state']='미정';self.record()
  self.data['requirements'][0]['state']='확정';self.plan.write_text(json.dumps(self.data))
  rc,r=self.runwork('record','--plan',str(self.plan),'--resolution-review',str(self.root/'missing'))
  self.assertNotEqual(rc,0,r)
 def test_independent_contract_review_resolves_without_reasking_user(self):
  self.req.write_bytes('전환해도 최초 발급에서 300초 기한을 유지한다.\r\n'.encode())
  self.data['requirements'][0].update(state='미정',expect='전환 후 기한 유지 여부')
  self.record()
  self.data['requirements'][0].update(state='확정',expect='전환해도 최초 300초 기한 유지')
  self.plan.write_text(json.dumps(self.data))
  command=['python3',str(TOOL.with_name('verify.py')),'prepare',
    '--request',str(self.work/'sources/0001.txt'),'--output',str(self.plan),
    '--conditions',str(self.work/'resolution-context.md')]
  prepared=subprocess.run(command,cwd=self.repo,text=True,capture_output=True)
  self.assertEqual(prepared.returncode,0,prepared.stderr+prepared.stdout)
  kept=json.loads(prepared.stdout)['kept']
  answer=json.dumps({'verdict':'OK','conditions':[{'id':'R1','result':'충족','evidence':'원문이 최초 발급에서 300초 유지라고 명시'},{'id': 'TV1', 'result': '충족', 'evidence': '대상 기준·현재 버전·검사 대조'}]})
  finish=subprocess.run(['python3',str(TOOL.with_name('verify.py')),'finish','--round',kept,'--check','PASS'],
    cwd=self.repo,input=answer,text=True,capture_output=True)
  self.assertEqual(finish.returncode,0,finish.stdout+finish.stderr)
  self.req.write_text('앞선 답을 바꿉니다. 전환마다 기한을 새로 시작해 주세요.')
  rc,r=self.runwork('record','--request',str(self.req),'--plan',str(self.plan),'--resolution-review',kept)
  self.assertNotEqual(rc,0,r)
  rc,r=self.runwork('record','--plan',str(self.plan),'--resolution-review',kept)
  self.assertEqual(rc,0,r)
  rc,r=self.runwork('check');self.assertEqual(r['check'],'PASS',r)

 def test_rollback_cannot_erase_answer(self):
  self.data['review_required']=False
  self.record()
  original=self.plan.read_text()
  self.req.write_text('after로 변경')
  self.data['requirements'][0].update(source=[1,2],expect='after',state='미확인')
  self.assertEqual(self.record()[0],0)
  self.plan.write_text(original)
  self.assertNotEqual(self.runwork('record','--plan',str(self.plan))[0],0)
  self.assertNotEqual(self.runwork('check')[1]['completion'],'verified')

 def test_unrelated_table_matches_only_reply(self):
  task=self.repo/'work/B'
  task.mkdir(parents=True)
  req,answer=task/'request.txt',task/'answer.txt'
  req.write_text('새 작업 B')
  answer.write_text('진행')
  old=self.repo/'work/ask/table.json'
  old.parent.mkdir()
  old.write_text(json.dumps({'request':'진행','rows':[{'id':'OLD','state':'정할 것'}]}))
  result=json.loads(subprocess.check_output(['python3',str(TOOL.with_name('verify.py')),'prepare',
      '--request',str(req),'--request',str(answer),'--output',str(req)],cwd=self.repo))
  self.assertEqual(json.loads((Path(result['kept'])/'pending.json').read_text())['open_decisions'],[])

 def test_exclusion_by_answer(self):
  self.req.write_text('재고 조회')
  self.runwork('record','--request',str(self.req))
  self.req.write_text('기존 재고는 제외해 주세요.')
  self.data['requirements'][0].update(source=[1,2],operation='조회',expect='기존 재고 제외',
      basis={'kind':'답','quote':self.req.read_text()},answer_turn=2,excluded=True)
  self.assertEqual(self.record()[0],0)

 def test_correction_needs_reconciled_plan(self):
  self.data['review_required']=False
  self.data['requirements'][0]['expect']='before'
  self.data['checks'][0]['argv']=['python3','-c','assert open("app.txt").read()=="before"']
  self.record()
  self.assertEqual(self.runwork('check')[1]['completion'],'verified')
  self.req.write_text('after로 변경')
  self.runwork('record','--request',str(self.req))
  self.assertEqual(self.runwork('check')[1]['completion'],'unverified')
  self.assertNotEqual(self.runwork('record','--plan',str(self.plan))[0],0)
  self.data['requirements'][0].update(source=[2],expect='after')
  self.data['checks'][0]['argv'][-1]='assert open("app.txt").read()=="after"'
  self.plan.write_text(json.dumps(self.data))
  self.assertEqual(self.runwork('record','--plan',str(self.plan))[0],0)
  self.assertEqual(self.runwork('check')[1]['check'],'FAIL')
  (self.repo/'app.txt').write_text('after')
  self.assertEqual(self.runwork('check')[1]['completion'],'verified')

 def test_question_without_policy_change(self):
  self.record()
  self.req.write_text('현재 동작을 알려주세요')
  self.runwork('record','--request',str(self.req))
  self.data['unchanged']={'2':'현재 상태를 확인한 질문으로 기존 조건 유지'}
  self.plan.write_text(json.dumps(self.data))
  self.assertEqual(self.runwork('record','--plan',str(self.plan))[0],0)
  self.assertEqual(self.runwork('check')[1]['check'],'PASS')

 def test_decision_in_plan_matches_original_turn(self):
  self.req.write_text('긴 원문'*4000)
  self.runwork('record','--request',str(self.req))
  self.data['requirements'][0].update(source=[1,2],operation='조회',expect='두 개 유지',
      basis={'kind':'답','quote':'두 개 유지'},answer_turn=2)
  self.req.write_text('세 개 유지')
  self.assertNotEqual(self.record()[0],0)
  self.data['requirements'][0].update(expect='세 개 유지',basis={'kind':'답','quote':'세 개 유지'})
  self.assertEqual(self.record()[0],0)
  # 대표 기록에는 같은 문장으로 시작한 이전 작업의 루트 표가 섞이지 않는다.
  path=self.repo/'work/ask/table.json'
  path.parent.mkdir(parents=True)
  path.write_text(json.dumps({'request':'긴 원문'*4000,'rows':[{'id':'old','state':'정할 것'}]}))
  self.runwork('check')
  rc,result=self.runwork('review')
  self.assertEqual(rc,0,result)
  kept=Path(result['kept'])
  self.assertEqual(json.loads((kept/'requests.json').read_text()),['긴 원문'*4000,'세 개 유지'])
  self.assertEqual(json.loads((kept/'pending.json').read_text())['open_decisions'],[])

 def test_interleaved_review_keeps_return(self):
  for name in ['A','B','A']:
   self.req.write_text(name)
   result=self.prepare_direct()
   rejected=self.finish_direct(result,{'verdict':'RETURN','return_reason':'다시 확인'})
  self.assertEqual(result['round'],2)
  self.assertEqual(rejected.returncode,4)

 def test_local_table_and_changed_evidence(self):
  task=self.repo/'work'/'job'
  path=task/'work/ask/table.json'
  path.parent.mkdir(parents=True)
  self.req=task/'request.txt'
  self.req.write_text('current')
  old=self.repo/'work/ask/table.json'
  old.parent.mkdir()
  old.write_text(json.dumps({'request':'other','rows':[]}))
  path.write_text(json.dumps({'request':'current','rows':[{'id':'choice','state':'정할 것'}]}))
  first=self.prepare_direct()
  ok={'verdict':'OK','conditions':[{'id':'TV1','result':'충족','evidence':'mock'}]}
  result=self.finish_direct(first,ok)
  self.assertEqual(json.loads(result.stdout)['completion'],'waiting-user')
  path.write_text(json.dumps({'request':'current','rows':[{'id':'choice','state':'안 본 것'}]}))
  second=self.prepare_direct()
  path.write_text('{}')
  self.assertEqual(json.loads(self.finish_direct(second,ok).stdout)['state'],'unverified')

 def test_recorded_review_includes_every_turn_and_rejects_partial_direct_input(self):
  self.work=self.repo/'work'/'print'
  turns=['공용화와 업무 경계 검토','재진입 시 상태 조회','앞서 정한 방향으로 진행']
  for text in turns[:2]:
   self.req.write_text(text)
   self.assertEqual(self.runwork('record','--request',str(self.req))[0],0)
  self.req.write_text(turns[2])
  self.data['requirements'][0].update(source=[1,2,3])
  self.assertEqual(self.record()[0],0)
  self.runwork('check')
  rc,result=self.runwork('review')
  self.assertEqual(rc,0,result)
  prompt=Path(result['prompt_file']).read_text()
  self.assertEqual(prompt.count('## 사용자 원문 '),3)
  for n,text in enumerate(turns,1):
   self.assertIn(f'## 사용자 원문 {n}\n{text}',prompt)
  self.req=self.work/'sources'/'0003.txt'
  with self.assertRaises(subprocess.CalledProcessError) as error:self.prepare_direct()
  self.assertIn('work.py review',error.exception.stderr)
  tool=str(TOOL.with_name('verify.py'))
  for order in ((2,3),(3,2,1)):
   args=[arg for n in order for arg in ('--request',str(self.work/'sources'/f'{n:04}.txt'))]
   res=subprocess.run(['python3',tool,'prepare',*args,'--output',str(self.plan),
       '--conditions',str(self.work/'resolution-context.md')],cwd=self.repo,text=True,capture_output=True)
   self.assertNotEqual(res.returncode,0)
   self.assertIn('기록 순서',res.stderr)
  self.req=self.repo/'work'/'unrelated'/'request.txt'
  self.req.parent.mkdir()
  self.req.write_text(turns[2])
  other=self.prepare_direct()
  self.assertNotIn(turns[0],Path(other['prompt_file']).read_text())

 def test_nested_record_blocks_partial_direct_review_and_map_only(self):
  self.work=self.repo/'work'/'job'/'record'
  for text in ('original','followup'):
   self.req.write_text(text)
   self.assertEqual(self.runwork('record','--request',str(self.req))[0],0)
  self.data['requirements'][0].update(source=[1,2])
  self.plan.write_text(json.dumps(self.data))
  self.assertEqual(self.runwork('record','--plan',str(self.plan))[0],0)
  self.req=self.work/'sources'/'0002.txt'
  for flag,path in [('--request',self.req),('--map',self.work/'work.md')]:
   with self.subTest(flag=flag):
    res=subprocess.run(['python3',str(TOOL.with_name('verify.py')),'prepare',flag,str(path),
        '--output',str(self.req)],cwd=self.repo,capture_output=True,text=True)
    self.assertNotEqual(res.returncode,0)
    self.assertIn('work.py review',res.stderr)

 def test_mixed_tasks_cannot_be_combined_by_argument_order(self):
  paths=[self.repo/'work'/key/'request.txt' for key in ('first','second')]
  for path in paths:
   path.parent.mkdir(parents=True)
   path.write_text('진행')
  for a,b in (paths,paths[::-1]):
   res=subprocess.run(['python3',str(TOOL.with_name('verify.py')),'prepare','--request',str(a),
      '--request',str(b),'--output',str(a)],cwd=self.repo,capture_output=True,text=True)
   self.assertNotEqual(res.returncode,0)
   self.assertIn('서로 다른 작업',res.stderr)

 def test_direct_review_invalidated_when_task_becomes_recorded(self):
  self.work=self.repo/'work'/'job'
  self.work.mkdir(parents=True)
  self.req=self.work/'request.txt'
  self.req.write_text('확인')
  direct=self.prepare_direct()
  self.assertEqual(self.record()[0],0)
  ok={'verdict':'OK','conditions':[{'id':'TV1','result':'충족','evidence':'mock'}]}
  self.assertEqual(json.loads(self.finish_direct(direct,ok).stdout)['completion'],'unverified')

 def test_partial_or_joined_request_never_drops_task_table(self):
  task=self.repo/'work'/'job'
  path=task/'ask/table.json'
  path.parent.mkdir(parents=True)
  self.req=task/'request.txt'
  self.req.write_text('first\nsecond')
  path.write_text(json.dumps({'request':'first','rows':[{'id':'choice','state':'정할 것'}]}))
  with self.assertRaises(subprocess.CalledProcessError):self.prepare_direct()

 def test_same_words_different_jobs_do_not_share_attempts(self):
  for job in ['A','B','A']:
   self.req=self.repo/'work'/job/'request.txt'
   self.req.parent.mkdir(parents=True,exist_ok=True)
   self.req.write_text('결정한 방향으로')
   r=self.prepare_direct()
   if job=='B':self.assertEqual(r['round'],1)
   self.finish_direct(r,{'verdict':'RETURN','return_reason':'수정'})
  self.assertEqual(r['round'],2)

 def test_table_appearing_during_review_invalidates_result(self):
  job=self.repo/'work'/'job'
  job.mkdir(parents=True)
  self.req=job/'request.txt'
  self.req.write_text('current')
  r=self.prepare_direct()
  (job/'ask').mkdir()
  (job/'ask/table.json').write_text(json.dumps({'request':'current','rows':[{'state':'정할 것'}]}))
  ok={'verdict':'OK','conditions':[{'id':'TV1','result':'충족','evidence':'mock'}]}
  self.assertEqual(json.loads(self.finish_direct(r,ok).stdout)['completion'],'unverified')

 def test_unresolved_table_cannot_be_bypassed_by_switching_to_plan(self):
  path=self.work/'ask/table.json'
  path.parent.mkdir(parents=True)
  path.write_text(json.dumps({'request':self.req.read_text(),'rows':[{'id':'f','state':'정할 것'}]}))
  self.data['review_required']=False
  self.record()
  self.assertEqual(self.runwork('check')[1]['completion'],'unverified')

if __name__=='__main__':unittest.main()
