"""Short-lived, single-use local pairing challenges. No GitHub credentials leave the agent."""
import secrets
import threading
import time

ORIGIN = 'https://dreamhub.animyou.workers.dev'
HOST = '127.0.0.1:47831'

def trusted_request(host, origin):
    return host == HOST and origin == ORIGIN

class Pairing:
    def __init__(self, clock=time.monotonic):
        self.clock=clock
        self.lock=threading.Lock()
        self.items={}
        self.last=-1000
    def _prune(self):
        now=self.clock()
        self.items={k:v for k,v in self.items.items() if v['until']>now}
    def request(self):
        with self.lock:
            self._prune()
            now=self.clock()
            if now-self.last<3 or any(v['state'] in ('pending','prompting') for v in self.items.values()):
                return None
            self.last=now
            key=secrets.token_urlsafe(32)
            self.items[key]={'state':'pending','until':now+120}
            return key
    def next_prompt(self):
        with self.lock:
            self._prune()
            for key,v in self.items.items():
                if v['state']=='pending':
                    v['state']='prompting'
                    return key
            return None
    def decide(self,key,approved):
        with self.lock:
            self._prune()
            if key in self.items and self.items[key]['state']=='prompting':
                self.items[key]['state']='approved' if approved else 'denied'
    def status(self,key,token):
        with self.lock:
            self._prune()
            v=self.items.get(key)
            if not v:return {'status':'expired'}
            state=v['state']
            if state=='approved':
                del self.items[key]
                return {'status':'approved','token':token}
            if state=='denied':
                del self.items[key]
                return {'status':'denied'}
            return {'status':'pending'}
    def clear(self):
        with self.lock:self.items.clear()
