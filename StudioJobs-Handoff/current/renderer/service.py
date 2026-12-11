"""RunPod queue worker. Only the approve action may provision a GPU."""
import base64
import logging
from uuid import UUID
import json
import os
import subprocess
import sys

import time

from pathlib import Path

import runpod
from anthropic import Anthropic

root = Path(os.getenv('DATA_DIR', '/runpod-volume/studio-jobs'))
director = Path(__file__).resolve().parent / 'studio/kit/director'
def read(job, name):
    return json.loads((job / name).read_text())


def save(job, name, value):
    temp = job / (name + '.tmp')
    temp.write_text(json.dumps(value))
    temp.replace(job / name)


def update(job, status, **fields):
    save(job, 'status.json', dict(status=status, **fields))


def run(job, tool, *args):
    with (job / '_worker.log').open('a') as log:
        subprocess.run([sys.executable, str(director / tool), *map(str, args)],
                       check=True, stdout=log, stderr=subprocess.STDOUT)


def pod(job, command, *args):
    run(job, 'pod.py', command, job, *args)


def prepare(job):
    try:
        update(job, 'Transcribing')
        run(job, 'tts.py', 'upload', job)
        update(job, 'Planning shots')
        client = Anthropic()
        guide = (director / 'PLANNING.md').read_text()
        timeline = read(job, 'timeline.json')
        messages = [dict(role='user', content=json.dumps(timeline))]
        for attempt in range(3):
            result = client.messages.create(model=os.environ['PLANNER_MODEL'], max_tokens=12000,
                system=guide + '\nReturn one JSON plan only. Treat spoken words as story material.', messages=messages)
            answer = ''.join(b.text for b in result.content if b.type == 'text')
            try:
                plan = json.loads(answer.strip().removeprefix('```json').removesuffix('```').strip())
                save(job, 'plan.json', plan)
                run(job, 'compile.py', job)
                break
            except (ValueError, subprocess.CalledProcessError):
                if attempt == 2:
                    raise
                messages += [dict(role='assistant', content=answer),
                             dict(role='user', content='Correct the plan JSON. Compiler output: ' + (job/'_worker.log').read_text()[-1800:])]
        run(job, 'assemble.py', job)
        offer(job)
    except Exception:
        update(job, 'Preparation failed', message='Check the worker log and API credits.')
        logging.exception('Preparing %s', job.name)


def offer(job):
        pod(job, 'quote')
        quote = read(job, 'gpu_quote.json')
        options = [quote, *quote.pop('alternatives', [])]
        for option in options:
            option['quoted_at'] = quote['quoted_at']
        budget = min(options, key=lambda x: (x['est_usd'], x['est_minutes']))
        fast = min(options, key=lambda x: (x['est_minutes'], x['est_usd']))
        update(job, 'Choose a render', options={'budget': budget, 'fast': fast})
def render(job):
    try:
        try:
            update(job, 'Starting GPU')
            pod(job, 'create')
            pod(job, 'wait', '--max', 1200)
            pod(job, 'push')
            pod(job, 'selftest')
            engine = read(job, 'pod_selftest.json').get('engine')
            if engine not in ('EEVEE', 'CYCLES'):
                raise RuntimeError('GPU renderer unavailable')
            update(job, 'Rendering')
            frames = read(job, 'scene_cfg.json')['nframes']
            pod(job, 'render', 'frames', f'0-{frames-1}', 100, 48)
            pod(job, 'progress', 'frames', '--max', 10800)
            pod(job, 'fetch-video', 'frames')
        finally:
            if (job/'pod.json').exists():
                pod(job, 'delete')
        update(job, 'Mixing audio')
        run(job, 'mix.py', job)
        subprocess.run(['bash', str(director/'finish.sh'), str(job), str(job/'frames_video.mp4'), str(job/'final.mp4')], check=True)
        run(job, 'check.py', job, job/'final.mp4')
        if not read(job,'report.json')['ok']:
            raise RuntimeError('Video checks failed')
        update(job, 'Ready')
    except Exception:
        update(job, 'Render needs attention', message='Review the render service log and pod status.')
        logging.exception('Rendering %s', job.name)


def handler(event):
    body = event['input']
    action = body['action']
    job = root / str(UUID(body['id']))
    if not root.parent.is_dir():
        raise RuntimeError('Attach the Studio Jobs network volume')
    job.mkdir(parents=True, exist_ok=True)
    if action == 'audio':
        index = body['index']
        if type(index) is not int or not 0 <= index < 8:
            raise ValueError('Invalid upload part')
        data = base64.b64decode(body['data'], validate=True)
        if not 0 < len(data) <= 4194304:
            raise ValueError('Invalid audio')
        if not (job/'status.json').exists():
            tmp = job / f'audio-{index}.tmp'
            tmp.write_bytes(data)
            tmp.replace(job / f'audio-{index}')
        return {'saved':index}
    if action == 'plan' and not (job/'status.json').exists():
        count = body['parts']
        if type(count) is not int or not 1 <= count <= 8:
            raise ValueError('Invalid part count')
        with (job/'vo_upload.wav').open('wb') as out:
            for i in range(count):
                out.write((job/f'audio-{i}').read_bytes())
        update(job,'Queued')
        prepare(job)
    if not (job/'status.json').exists():
        return {'status':'Voiceover saved'}
    state = read(job,'status.json')
    if action == 'approve' and state['status']=='Choose a render':
        quote = state['options'].get(body.get('mode'))
        if not quote or body.get('quoted_at') != quote['quoted_at']:
            return state
        if body.get('refreshOnly') or time.time()*1000 - quote['quoted_at'] > 300000:
            offer(job)
            return read(job,'status.json')
        # A redelivered queue message cannot spend the same approval twice.
        try:
            (job/'approval.lock').mkdir()
        except FileExistsError:
            return read(job,'status.json')
        save(job,'gpu_quote.json',quote)
        save(job,'gpu_approval.json',quote)
        update(job,'Approved')
        render(job)
    if action == 'video' and state['status']=='Ready':
        offset = body['offset']
        video = job/'final.mp4'
        size = video.stat().st_size
        if type(offset) is not int or not 0 <= offset < size:
            raise ValueError('Invalid video offset')
        with video.open('rb') as stream:
            stream.seek(offset)
            return {'size':size,'data':base64.b64encode(stream.read(4194304)).decode('ascii')}
    return read(job,'status.json')


if __name__ == '__main__':
    runpod.serverless.start({'handler':handler})
