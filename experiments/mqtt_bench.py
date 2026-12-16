"""E01: real loopback MQTT broker, isolated inside the tools container."""
import argparse,csv,os,secrets,socket,subprocess,tempfile,threading,time,uuid
from pathlib import Path
import paho.mqtt.client as mqtt
from unified.science import spec,trace

def run_profile(profile,blocks,count,connections,out):
    with tempfile.TemporaryDirectory(prefix='mqtt-e01-') as td:
        d=Path(td); password=secrets.token_hex(24)
        # Bind only to loopback inside a disposable container.
        with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        conf=('user root\n' if os.getuid()==0 else '')+f'listener {port} 127.0.0.1\npersistence false\nallow_anonymous '+('true' if profile=='P0' else 'false')+'\n'
        if profile!='P0':
            subprocess.run(['mosquitto_passwd','-b','-c',str(d/'passwd'),'test',password],check=True,stdout=subprocess.DEVNULL)
            conf+=f'password_file {d/"passwd"}\n'
        if profile=='P2':
            subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','2','-subj','/CN=localhost',
                '-addext','subjectAltName=DNS:localhost,IP:127.0.0.1','-keyout',str(d/'key.pem'),'-out',str(d/'cert.pem')],
                check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            conf+=f'certfile {d/"cert.pem"}\nkeyfile {d/"key.pem"}\n'
        (d/'broker.conf').write_text(conf)
        broker=subprocess.Popen(['mosquitto','-c',str(d/'broker.conf')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def client(subscriber=False,callback=None):
            c=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id=uuid.uuid4().hex,protocol=mqtt.MQTTv311)
            connected=threading.Event(); subscribed=threading.Event(); failures=[]
            if profile!='P0':c.username_pw_set('test',password)
            if profile=='P2':c.tls_set(ca_certs=str(d/'cert.pem'))
            def on_connect(c,u,f,reason,p):
                if reason.is_failure:failures.append(str(reason))
                elif subscriber:c.subscribe('research/latency',qos=1)
                connected.set()
            c.on_connect=on_connect;c.on_subscribe=lambda *_:subscribed.set()
            if callback:c.on_message=callback
            tic=time.monotonic_ns()
            try:
                c.connect('localhost',port,30);c.loop_start()
                if not connected.wait(5) or failures:raise RuntimeError('MQTT connection rejected or timed out')
                latency=time.monotonic_ns()-tic
                if subscriber and not subscribed.wait(5):raise RuntimeError('subscription missing')
                return c,latency
            except BaseException:
                c.disconnect();c.loop_stop();raise
        def close(c):
            c.disconnect();c.loop_stop()
        try:
            time.sleep(.4)
            if broker.poll() is not None:raise RuntimeError('isolated broker failed')
            with (out/'connections.csv').open('a',newline='') as f:
                writer=csv.writer(f)
                for i in range(connections):
                    try:c,ns=client();close(c);writer.writerow([profile,i,ns,True,''])
                    except Exception as exc:writer.writerow([profile,i,'',False,str(exc)])
            with (out/'messages.csv').open('a',newline='') as f:
                writer=csv.writer(f)
                for block in range(blocks):
                    receipts={};lock=threading.Lock()
                    def received(c,u,m):
                        key=m.payload[:36].decode()
                        with lock:receipts.setdefault(key,[]).append(time.monotonic_ns())
                    sub,_=client(True,received);pub=None
                    try:
                        pub,_=client();sent={}
                        for _ in range(10):
                            key=str(uuid.uuid4());pub.publish('research/latency',key.encode()+b' '*(1024-36),1).wait_for_publish(2);time.sleep(.1)
                        start=time.monotonic()
                        for i in range(count):
                            time.sleep(max(0,start+i/10-time.monotonic()))
                            key=str(uuid.uuid4());sent[key]=(i,time.monotonic_ns())
                            pub.publish('research/latency',key.encode()+b' '*(1024-36),qos=1,retain=False)
                        time.sleep(5.1)
                        with lock:
                            for key,(i,t0) in sent.items():
                                r=receipts.get(key,[]);within=[v for v in r if 0<=v-t0<=5_000_000_000]
                                writer.writerow([profile,block,i,key,t0,r[0] if r else '',len(r),len(within),1024])
                        f.flush();trace('mqtt_block_finished',profile=profile,block=block,messages=count)
                    finally:
                        if pub:close(pub)
                        close(sub)
        finally:
            broker.terminate();broker.wait(timeout=10)

def main():
    s=spec();out=Path(s['_directory'])
    for name,header in [('messages.csv',['profile','block','message_index','message_id','sent_ns','received_ns','receipts','within_window','bytes']),
                        ('connections.csv',['profile','connection_index','latency_ns','success','reason'])]:
        (out/name).write_text(','.join(header)+'\n')
    failed=False
    for profile in ('P0','P1','P2'):
        try:run_profile(profile,s['blocks'],s['messages_per_block'],s['connections'],out)
        except Exception as exc:
            trace('mqtt_profile_failed',profile=profile,reason=str(exc));failed=True
    trace('trial_finished',partial=failed)
    return int(failed)
if __name__=='__main__':raise SystemExit(main())
