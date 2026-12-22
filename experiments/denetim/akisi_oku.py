"""Bu dosya sumo-bridge konteynerinde çalışır. Kafka'da yalnız bu deneyin aralığını okur."""
import json
import os
import sys
import time
import uuid
from pathlib import Path
from confluent_kafka import Consumer, TopicPartition

def oku(eylem, rid):
    topic = os.environ['TOPIC_RAW']
    yol = Path('/results') / ('denetim_' + rid)
    c = Consumer({'bootstrap.servers': os.environ['KAFKA_BOOTSTRAP'],
                  'group.id': 'kontrol-' + uuid.uuid4().hex,
                  'enable.auto.commit': False, 'auto.offset.reset': 'error'})
    try:
        bilgi = c.list_topics(topic, timeout=20).topics[topic]
        if bilgi.error or not bilgi.partitions:
            raise RuntimeError(str(bilgi.error or 'Kafka bölümü yok'))
        sinir = {str(i): c.get_watermark_offsets(TopicPartition(topic,i), timeout=20)
                 for i in bilgi.partitions}
        if eylem == 'basla':
            yol.mkdir()
            (yol/'offset.json').write_text(json.dumps(sinir))
            print(json.dumps({'tls':os.environ['TLS_IDS'].split(',')}))
            return
        once = json.loads((yol/'offset.json').read_text())
        if set(once) != set(sinir):
            raise RuntimeError('Kafka bölüm sayısı değişti')
        with (yol/'ham.jsonl').open('wb') as out:
            for p, (_, start) in once.items():
                low, end = sinir[p]
                if not low <= start <= end:
                    raise RuntimeError('Kafka kayıt aralığı artık mevcut değil')
                if start == end:
                    continue
                c.assign([TopicPartition(topic, int(p), start)])
                limit = time.monotonic() + 90
                while start < end:
                    if time.monotonic() > limit:
                        raise TimeoutError('Kafka okuma zaman aşımı')
                    for msg in c.consume(1000, timeout=1):
                        if msg.error():
                            raise RuntimeError(str(msg.error()))
                        start = msg.offset()+1
                        if msg.offset() >= end:
                            break
                        d = json.loads(msg.value())
                        if d.get('run_id') == rid:
                            out.write(json.dumps(d, ensure_ascii=False).encode()+b'\n')
    finally:
        c.close()

if __name__ == '__main__':
    oku(*sys.argv[1:])
