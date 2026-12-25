"""Deterministic fixtures for local wiring tests only. Never included in Lambda."""
import hashlib,re
from .engine import UNKNOWN,unit
class Fixture:
    def embed(self,text):
        v=[0.0]*512
        for word in re.findall('[a-z0-9]+',text.lower()):
            v[int(hashlib.sha256(word.rstrip('s').encode()).hexdigest()[:6],16)%512]+=1
        if not any(v):v[0]=1
        return unit(v),0
    def generate(self,prompt):
        q=prompt.split('Question: ')[-1].lower()
        if 'Evidence:\n' not in prompt:a='Offline fixture. No inference.'
        else:
            facts=[]
            for word,needle,answer in [('threshold','12 consecutive','12 consecutive minutes'),('often','every 2 minutes','Every 2 minutes'),('s1','within 15 minutes','Within 15 minutes'),('pilot','7 vehicles','7 vehicles')]:
                if word in q:
                    for i,body in re.findall(r'\[(\d+)\] (.*?)(?=\n\[\d+\]|\nQuestion:)',prompt,re.S):
                        if needle in body:facts.append(f'{answer} [{i}].');break
            if not facts or 'salary' in q:facts.append(UNKNOWN)
            a=' '.join(facts)
        return a,{},'fixture'
