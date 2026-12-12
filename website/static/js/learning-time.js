(() => {
  const config=window.LRNMATH_CONFIG||{};
  if(!config.authConfigured||!config.supabaseUrl||!config.supabasePublishableKey||!window.supabase)return;
  const authStorage={
    getItem:key=>sessionStorage.getItem(key)||localStorage.getItem(key),
    setItem:(key,value)=>{const target=sessionStorage.getItem(key)?sessionStorage:localStorage;target.setItem(key,value);(target===sessionStorage?localStorage:sessionStorage).removeItem(key);},
    removeItem:key=>{sessionStorage.removeItem(key);localStorage.removeItem(key);},
  };
  const auth=window.supabase.createClient(config.supabaseUrl,config.supabasePublishableKey,{auth:{storage:authStorage,persistSession:true,autoRefreshToken:true}});
  const tabId=crypto.randomUUID(), idleLimit=60_000, tickMs=10_000;
  let userId="",queueKey="",leaseKey="",leader=false,visible=!document.hidden,lastActivity=Date.now(),lastTick=performance.now(),activeSeconds=0,sending=false,retryAt=0;
  let queue=[];
  const persist=()=>{try{localStorage.setItem(queueKey,JSON.stringify(queue));}catch{}};
  function claimLease(){
    if(!userId)return false;
    const now=Date.now();let current;
    try{current=JSON.parse(localStorage.getItem(leaseKey)||"null");}catch{}
    if(current&&current.tab!==tabId&&current.expires>now){leader=false;return false;}
    try{localStorage.setItem(leaseKey,JSON.stringify({tab:tabId,expires:now+25_000}));}catch{}
    leader=true;return true;
  }
  function enqueue(seconds){
    if(seconds<1)return;
    queue.push({event_key:crypto.randomUUID(),seconds:Math.min(30,seconds),occurred_at:new Date().toISOString()});persist();
  }
  async function flush(keepalive=false){
    if(sending||!queue.length||!navigator.onLine||Date.now()<retryAt)return;
    sending=true;
    try{
      let current=await auth.auth.getSession();
      if(current.error||!current.data.session)return;
      while(queue.length&&navigator.onLine){
        const item=queue[0];
        let response=await fetch("/api/v1/me/learning-time",{method:"POST",keepalive,
          headers:{Authorization:`Bearer ${current.data.session.access_token}`,"Content-Type":"application/json"},
          body:JSON.stringify(item),signal:keepalive?undefined:AbortSignal.timeout(8000)});
        if(response.status===401){const refreshed=await auth.auth.refreshSession();if(refreshed.error||!refreshed.data.session)break;current=refreshed;response=await fetch("/api/v1/me/learning-time",{method:"POST",keepalive,headers:{Authorization:`Bearer ${current.data.session.access_token}`,"Content-Type":"application/json"},body:JSON.stringify(item),signal:keepalive?undefined:AbortSignal.timeout(8000)});}
        if(!response.ok){if(response.status===429)retryAt=Date.now()+300_000;break;}
        queue.shift();persist();
      }
    }catch{retryAt=Date.now()+30_000;}finally{sending=false;}
  }
  function tick(forceFlush=false){
    const now=performance.now(),elapsed=Math.min(tickMs,(now-lastTick)/1000);lastTick=now;
    if(leader&&visible&&Date.now()-lastActivity<=idleLimit){
      activeSeconds+=Math.max(0,elapsed);
      while(activeSeconds>=30){enqueue(30);activeSeconds-=30;}
    }
    if(forceFlush&&activeSeconds>=1){const amount=Math.floor(activeSeconds);enqueue(amount);activeSeconds-=amount;}
    if(queue.length>=2||forceFlush)flush(forceFlush);
  }
  function activity(){lastActivity=Date.now();if(!leader)claimLease();}
  ["pointerdown","keydown","scroll","touchstart","mousemove"].forEach(name=>addEventListener(name,activity,{passive:true,capture:true}));
  document.addEventListener("visibilitychange",()=>{
    if(document.hidden){tick(true);visible=false;}
    else{visible=true;lastTick=performance.now();lastActivity=Date.now();claimLease();flush();}
  });
  addEventListener("pagehide",()=>tick(true));
  addEventListener("online",()=>flush());
  addEventListener("storage",event=>{if(event.key===leaseKey&&event.newValue){try{const value=JSON.parse(event.newValue);if(value.tab!==tabId&&value.expires>Date.now())leader=false;}catch{}}});
  setInterval(()=>{if(!leader)claimLease();tick();},tickMs);
  setInterval(()=>{if(leader)claimLease();flush();},8_000);
  auth.auth.getSession().then(({data,error})=>{
    if(error||!data.session?.user?.id)return;
    userId=data.session.user.id;queueKey=`lrnmath.learning-time.queue.${userId}`;leaseKey=`lrnmath.learning-time.lease.${userId}`;
    try{const saved=JSON.parse(localStorage.getItem(queueKey)||"[]");if(Array.isArray(saved))queue=saved.filter(x=>x&&typeof x.event_key==="string"&&Number.isInteger(x.seconds)&&x.seconds>0&&x.seconds<=30).map(x=>({...x,occurred_at:x.occurred_at||new Date().toISOString()}));}catch{queue=[];}
    claimLease();flush();
  }).catch(()=>{});
  auth.auth.onAuthStateChange((_event,session)=>{
    if(!session?.user?.id||session.user.id===userId)return;
    if(userId&&leader){try{localStorage.removeItem(leaseKey);}catch{}}
    userId=session.user.id;queueKey=`lrnmath.learning-time.queue.${userId}`;leaseKey=`lrnmath.learning-time.lease.${userId}`;queue=[];activeSeconds=0;claimLease();
    try{const saved=JSON.parse(localStorage.getItem(queueKey)||"[]");if(Array.isArray(saved))queue=saved.filter(x=>x&&typeof x.event_key==="string"&&Number.isInteger(x.seconds)&&x.seconds>0&&x.seconds<=30).map(x=>({...x,occurred_at:x.occurred_at||new Date().toISOString()}));}catch{}
    flush();
  });
})();
