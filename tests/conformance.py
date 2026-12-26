#!/usr/bin/env python
##    This file is part of YunBridge.
##
##    Plays the sketch side of the Bridge protocol, packet by packet, and
##    records every answer. It runs on Python 2.7 and on Python 3, so the
##    original bridge can be recorded and compared with a changed one:
##
##      conformance.py record FILE     [scenario...] [-- command]
##      conformance.py check  FILE...  [scenario...] [-- command]
##
##    The command starts the bridge, the default is the one in this repository.
##
##    original.json  recorded from YunBridge 1.6.1 on an Arduino Yun
##    fixed.json     the cases where the original crashed

from __future__ import print_function
import json, os, select, shutil, socket, struct, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
BRIDGE = [sys.executable, '-u', 'bridge.py']
if not os.path.exists('/usr/bin/bridge-started'):
  # Not on a Yun: leave out the scripts that switch its LED
  BRIDGE = [sys.executable, '-u', '-c', 'import runpy, subprocess, sys; '
            'subprocess.call = lambda cmd: 0; sys.path.insert(0, "."); '
            'runpy.run_path("bridge.py", run_name="__main__")']
BRIDGE_DIR = os.path.join(HERE, '..', 'bridge')
MAILBOX, CONSOLE = 5700, 6571
DEAD, SILENT = '<bridge died>', '<no answer>'


def b(*values):
  return struct.pack('%dB' % len(values), *values)

def port16(port):
  return struct.pack('>H', port)

def text(data):
  # one character per byte, so that any answer fits into JSON
  return data.decode('latin-1')

def crc16(data):
  crc = 0xFFFF
  for v in bytearray(data):
    v ^= crc & 0xFF
    v ^= (v << 4) & 0xFF
    crc = (((v << 8) | (crc >> 8)) ^ (v >> 4) ^ (v << 3)) & 0xFFFF
  return crc


class Sketch:
  def __init__(self, log):
    self.log = log
    self.index = 0
    self.err = tempfile.TemporaryFile()
    self.proc = subprocess.Popen(BRIDGE, cwd=BRIDGE_DIR, stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=self.err, bufsize=0)
    # The bridge is ready as soon as it answers the first handshake
    end = time.time() + 60
    while time.time() < end:
      if self.exchange(b'XX100', wait=1) == b'\x00161':
        break
      if self.proc.poll() is not None:
        raise SystemExit('bridge does not start:\n' + self.stderr())
    else:
      raise SystemExit('bridge does not answer')
    self.drain()

  def stderr(self):
    self.err.seek(0)
    return self.err.read().decode('utf-8', 'replace')

  def drain(self):
    while self.byte(0.3):
      pass

  def byte(self, wait):
    if not select.select([self.proc.stdout], [], [], wait)[0]:
      return b''
    return os.read(self.proc.stdout.fileno(), 1)

  def packet(self, index, payload):
    data = b(0xFF, index) + port16(len(payload)) + payload
    return data + port16(crc16(data))

  def raw(self, data):
    try:
      os.write(self.proc.stdin.fileno(), data)
    except OSError:
      pass

  def answer(self, wait=8):
    end = time.time() + wait
    while time.time() < end:
      c = self.byte(0.2)
      if not c:
        if self.proc.poll() is not None:
          return DEAD
        continue
      if c != b'\xff':
        continue
      data = c
      need = 4
      while len(data) < need:
        c = self.byte(2)
        if not c:
          time.sleep(1)
          return DEAD if self.proc.poll() is not None else SILENT
        data += c
        if len(data) == 4:
          need = 6 + struct.unpack('>H', data[2:4])[0]
      if port16(crc16(data[:-2])) != data[-2:]:
        return '<bad crc>'
      self.answer_index = ord(data[1:2])
      return data[4:-2]
    return SILENT

  def exchange(self, payload, wait=8):
    self.raw(self.packet(self.index, payload))
    res = self.answer(wait)
    if res not in (DEAD, SILENT):
      self.index = (self.index + 1) & 0xFF
    return res

  # Send a command and record the answer
  def cmd(self, name, payload):
    res = self.exchange(payload)
    self.note(name, res)
    return res

  def note(self, name, value):
    if isinstance(value, bytes):
      value = text(value)
    self.log.append([name, value])

  # Repeat a command until it answers something else than `idle`
  def until(self, name, payload, idle, wait=10):
    end = time.time() + wait
    while True:
      res = self.exchange(payload)
      if res != idle or time.time() > end:
        self.note(name, res)
        return res
      time.sleep(0.02)

  # Collect the pieces of an answer until it has the expected length
  def collect(self, name, payload, length, wait=20):
    end, data = time.time() + wait, b''
    while len(data) < length and time.time() < end:
      res = self.exchange(payload)
      if res in (DEAD, SILENT):
        data = res
        break
      data += res
    self.note(name, data)
    return data

  def stop(self):
    if self.proc.poll() is None:
      self.proc.kill()
    self.proc.wait()
    self.proc.stdin.close()
    self.proc.stdout.close()
    self.err.close()


def tcp(port):
  # create_connection() needs the idna codec, python3-light does not have it
  s = socket.socket()
  s.settimeout(5)
  s.connect(('127.0.0.1', port))
  s.settimeout(8)
  return s

def read_socket(s, length):
  data = b''
  try:
    while len(data) < length:
      chunk = s.recv(length - len(data))
      if not chunk:
        break
      data += chunk
  except socket.timeout:
    pass
  return data

# The order of keys in JSON objects has no meaning, so compare them sorted
def read_json(s):
  data = u''
  while True:
    try:
      chunk = s.recv(4096)
    except socket.timeout:
      return '<incomplete> ' + data
    if not chunk:
      return '<closed> ' + data
    data += text(chunk)
    try:
      return json.dumps(json.loads(data), sort_keys=True)
    except ValueError:
      pass

# Differences to the original that come with Python 3
KNOWN = {
  # The position in a file opened for appending starts at its end, not at 0
  'files': 'tell appending',
}

EVERY_BYTE = b(*range(256))
scenarios = []

def scenario(f):
  scenarios.append(f)
  return f


@scenario
def handshake(s, tmp):
  s.cmd('wrong version', b'XX999')
  s.cmd('wrong command', b'XY100')
  s.cmd('begin', b'XX100')

@scenario
def packets(s, tmp):
  s.cmd('store', b'Dkey\xfeone')
  # The answer got lost: the same index again must repeat the answer only
  s.raw(s.packet((s.index - 1) & 0xFF, b'Dkey\xfetwo'))
  s.note('repeated packet', s.answer())
  s.cmd('not stored twice', b'dkey')
  s.raw(b'noise' + s.packet(s.index, b'dkey'))
  s.note('noise before a packet', s.answer())
  s.index = (s.index + 1) & 0xFF
  broken = bytearray(s.packet(s.index, b'dkey'))
  broken[-1] ^= 1
  s.raw(bytes(broken))
  s.note('broken crc', s.answer(1.5))
  s.raw(s.packet(s.index, b'dkey')[:5])
  s.note('half a packet', s.answer(1.5))
  s.cmd('works afterwards', b'dkey')
  for i in range(300):
    if s.exchange(b'dkey') != b'one':
      s.note('index overflow', 'failed at %d' % i)
      break
  else:
    s.note('index overflow', 'ok')
  s.cmd('long packet', b'Dlong\xfe' + b'x' * 1000)
  s.cmd('long answer', b'dlong')

@scenario
def quit(s, tmp):
  s.raw(s.packet(s.index, b'XXXXX'))
  time.sleep(1)
  out = b''
  while True:
    c = s.byte(1)
    if not c:
      break
    out += c
  s.note('output', out.replace(s.packet(s.index, b''), b'<empty answer>'))
  s.note('exit code', s.proc.wait())

@scenario
def processes(s, tmp):
  r = s.cmd('run', b'Rsh\xfe-c\xfeprintf "a\\377b"; echo err >&2; exit 3')
  s.cmd('wait', b'W' + r[1:])
  s.cmd('running after exit', b'r' + r[1:])
  s.cmd('available', b'o' + r[1:])
  s.cmd('read 2', b'O' + r[1:] + b(2))
  s.cmd('read rest', b'O' + r[1:] + b(20))
  s.cmd('read nothing', b'O' + r[1:] + b(20))
  s.cmd('available nothing', b'o' + r[1:])
  s.cmd('clean up', b'w' + r[1:])
  s.cmd('clean up twice', b'w' + r[1:])
  r = s.cmd('second run', b'Rcat')
  s.cmd('running', b'r' + r[1:])
  s.cmd('no output yet', b'O' + r[1:] + b(9))
  s.cmd('nothing available yet', b'o' + r[1:])
  s.cmd('write', b'I' + r[1:] + EVERY_BYTE)
  s.collect('every byte', b'O' + r[1:] + b(50), 256)
  s.cmd('kill', b'w' + r[1:])
  s.cmd('running after kill', b'r' + r[1:])
  s.cmd('unknown program', b'R/does/not/exist')
  s.cmd('empty program', b'R')
  s.cmd('not executable', b'R/etc/passwd')
  r = s.cmd('killed by signal', b'Rsh\xfe-c\xfekill -9 $$')
  s.cmd('wait for killed', b'W' + r[1:])
  r = s.cmd('lots of output', b'Rsh\xfe-c\xfei=0; while [ $i -lt 400 ]; do echo line $i; i=$((i+1)); done')
  s.collect('all of it', b'O' + r[1:] + b(255), sum(len('line %d\n' % i) for i in range(400)))
  s.cmd('unknown id running', b'r\xc8')
  s.cmd('unknown id wait', b'W\xc8')
  s.cmd('unknown id read', b'O\xc8\x10')
  s.cmd('unknown id available', b'o\xc8')
  s.cmd('unknown id write', b'I\xc8hello')
  r = s.cmd('argument bytes', b'Recho\xfe\xc3\xa4 \xe4')
  s.until('argument bytes back', b'O' + r[1:] + b(32), b'')

@scenario
def files(s, tmp):
  name = os.path.join(tmp, 'file').encode()
  r = s.cmd('open for writing', b'Fw' + name)
  f = r[1:]
  s.cmd('write', b'g' + f + EVERY_BYTE)
  s.cmd('tell', b'S' + f)
  s.cmd('size', b't' + f)
  s.cmd('seek', b's' + f + b(0, 0, 0, 5))
  s.cmd('tell after seek', b'S' + f)
  s.cmd('close', b'f' + f)
  s.cmd('close twice', b'f' + f)
  s.cmd('tell closed', b'S' + f)
  s.cmd('size closed', b't' + f)
  r = s.cmd('open for reading', b'Fr' + name)
  f = r[1:]
  s.cmd('read', b'G' + f + b(255))
  s.cmd('read last', b'G' + f + b(255))
  s.cmd('read at the end', b'G' + f + b(255))
  s.cmd('seek again', b's' + f + b(0, 0, 0, 254))
  s.cmd('read after seek', b'G' + f + b(9))
  s.cmd('close reading', b'f' + f)
  r = s.cmd('open for appending', b'Fa' + name)
  f = r[1:]
  s.cmd('tell appending', b'S' + f)
  s.cmd('append', b'g' + f + b'end')
  s.cmd('size appended', b't' + f)
  s.cmd('close appending', b'f' + f)
  with open(name, 'rb') as g:
    s.note('content', g.read())
  s.cmd('missing file', b'Fr' + name + b'.missing')
  s.cmd('directory', b'Fr' + tmp.encode())
  s.cmd('is directory', b'i' + tmp.encode())
  s.cmd('is no directory', b'i' + name)
  s.cmd('non-ascii name', b'Fw' + name + b'\xc3\xa4\xe4')

@scenario
def datastore(s, tmp):
  s.cmd('missing', b'dnothing')
  s.cmd('put', b'Dkey\xfevalue')
  s.cmd('get', b'dkey')
  s.cmd('put empty', b'Dempty\xfe')
  s.cmd('get empty', b'dempty')
  s.cmd('put without separator', b'Dkey')
  s.cmd('put too many', b'Da\xfeb\xfec')
  s.cmd('put utf-8', b'Dutf\xfegr\xc3\xbc\xc3\x9fe')
  s.cmd('get utf-8', b'dutf')
  c = tcp(MAILBOX)
  def ask(name, data):
    c.sendall(data)
    # keep the bridge running its loop
    s.note(name, read_json(c))
  ask('json get', b'{"command":"get","key":"key"}')
  ask('json get utf-8', b'{"command":"get","key":"utf"}')
  ask('json get missing', b'{"command":"get","key":"nothing"}')
  ask('json put', b'{"command":"put","key":"k2","value":"v \\"2\\" \\\\ / \\n\\t"}')
  s.cmd('get from json', b'dk2')
  ask('json put utf-8', b'{"command":"put","key":"k3","value":"\xc3\xa4\xe2\x82\xac"}')
  s.cmd('get utf-8 from json', b'dk3')
  ask('json get all', b'{"command":"get"}')
  ask('json delete', b'{"command":"delete","key":"k2"}')
  ask('json delete missing', b'{"command":"delete","key":"k2"}')
  s.cmd('deleted', b'dk2')
  c.sendall(b' {"command":"put","key":"split",')
  time.sleep(0.5)
  ask('json in pieces', b'"value":"\xc3\xa4"}')
  ask('json number', b'{"command":"put","key":"n","value":[1,-2,2.5,true,false,null,{"a":"b"}]}')
  c.sendall(b'{"command":"unknown"}{"no":"command"}')
  ask('works afterwards', b'{"command":"get","key":"key"}')
  c.close()

@scenario
def datastore_binary(s, tmp):
  s.cmd('put binary', b'Dbin\xfe\x01\x80\xff"\\')
  s.cmd('get binary', b'dbin')
  c = tcp(MAILBOX)
  c.sendall(b'{"command":"get","key":"bin"}')
  want = b'"\x01\x80\xff\\"\\\\"'
  data = b''
  while want not in data and len(data) < 200:
    chunk = c.recv(100)
    if not chunk:
      break
    data += chunk
  s.note('binary over json', 'unchanged' if want in data else data)
  c.close()

@scenario
def mailbox(s, tmp):
  s.cmd('empty', b'n')
  s.cmd('read empty', b'm')
  c = tcp(MAILBOX)
  c.sendall(b'{"command":"raw","data":"hello \xc3\xa4"}{"command":"raw","data":"second"}')
  s.until('available', b'n', b'\x00\x00')
  s.cmd('read', b'm')
  s.until('second available', b'n', b'\x00\x00')
  s.cmd('read second', b'm')
  s.cmd('empty again', b'n')
  s.cmd('send', b'Mto linux \xc3\xa4')
  s.note('received', read_json(c))
  s.cmd('send json', b'J{"a":[1,"\xc3\xa4"]}')
  s.note('json received', read_json(c))
  s.cmd('send broken json', b'J{"a":')
  s.note('broken json received', read_json(c))
  long = b'y' * 700
  c.sendall(b'{"command":"raw","data":"' + long + b'"}')
  s.until('long available', b'n', b'\x00\x00')
  s.cmd('read long', b'm')
  c.close()

@scenario
def console(s, tmp):
  s.cmd('not connected', b'a')
  s.cmd('write to nobody', b'Plost')
  s.cmd('read nothing', b'p\x20')
  c = tcp(CONSOLE)
  s.until('connected', b'a', b'\x00')
  s.cmd('write', b'P' + EVERY_BYTE)
  s.note('received', read_socket(c, 256))
  c.sendall(EVERY_BYTE)
  s.collect('read', b'p\x40', 256)
  d = tcp(CONSOLE)
  time.sleep(0.5)
  c.sendall(b'echo')
  s.note('echo to the other client', read_socket(d, 4))
  s.collect('echo read', b'p\x40', 4)
  c.close()
  time.sleep(0.5)
  s.cmd('one left', b'a')
  d.close()
  s.until('disconnected', b'a', b'\x01')

@scenario
def tcp_server(s, tmp):
  port = 25555
  s.cmd('accept without server', b'k')
  s.cmd('listen', b'N' + port16(port) + b'127.0.0.1')
  s.cmd('nobody', b'k')
  c = tcp(port)
  i = s.until('accept', b'k', b'')
  s.cmd('connected', b'L' + i)
  s.cmd('connecting', b'c' + i)
  s.cmd('read nothing', b'K' + i + b(9))
  c.sendall(EVERY_BYTE)
  s.collect('read', b'K' + i + b(100), 256)
  s.cmd('write', b'l' + i + EVERY_BYTE)
  s.note('received', read_socket(c, 256))
  d = tcp(port)
  j = s.until('second client', b'k', b'')
  s.cmd('write to all', b'ball')
  s.note('first got', read_socket(c, 3))
  s.note('second got', read_socket(d, 3))
  s.cmd('close first', b'j' + i)
  s.note('first closed', read_socket(c, 1))
  s.cmd('connected after close', b'L' + i)
  s.cmd('read after close', b'K' + i + b(9))
  s.cmd('write after close', b'l' + i + b'x')
  s.cmd('close twice', b'j' + i)
  d.sendall(b'bye')
  d.close()
  s.until('client gone', b'L' + j, b'\x01')
  s.collect('read what is left', b'K' + j + b(9), 3)
  s.cmd('listen again', b'N' + port16(port + 1) + b'127.0.0.1')
  c.close()

@scenario
def tcp_client(s, tmp):
  l = socket.socket()
  l.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
  l.bind(('127.0.0.1', 25557))
  l.listen(1)
  l.settimeout(8)
  i = s.cmd('connect', b'C' + port16(25557) + b'127.0.0.1')
  s.until('no longer connecting', b'c' + i, b'\x01')
  s.cmd('connected', b'L' + i)
  c, address = l.accept()
  c.settimeout(8)
  s.cmd('write', b'l' + i + b'GET / HTTP/1.0\r\n\r\n')
  s.note('request', read_socket(c, 18))
  c.sendall(b'z' * 5000)
  s.collect('answer', b'K' + i + b(200), 5000)
  c.close()
  s.until('server closed', b'L' + i, b'\x01')
  l.close()
  i = s.cmd('connect by name', b'C' + port16(25557) + b'localhost')
  s.until('refused', b'c' + i, b'\x01')
  s.cmd('not connected', b'L' + i)

@scenario
def udp(s, tmp):
  u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
  u.bind(('127.0.0.1', 25560))
  u.settimeout(8)
  i = s.cmd('create', b'e' + port16(25559) + b'127.0.0.1')[1:]
  s.cmd('nothing received', b'Q' + i)
  s.cmd('nothing available', b'U' + i)
  s.cmd('no address', b'T' + i)
  s.cmd('read nothing', b'u' + i + b(9))
  s.cmd('write without begin', b'h' + i + b'x')
  s.cmd('end without begin', b'H' + i)
  s.cmd('begin', b'E' + i + port16(25560) + b'127.0.0.1')
  s.cmd('write', b'h' + i + b'one \xff')
  s.cmd('write more', b'h' + i + b'two')
  s.cmd('end', b'H' + i)
  s.note('received', u.recv(100))
  u.sendto(EVERY_BYTE, ('127.0.0.1', 25559))
  s.until('packet', b'Q' + i, b'\x00\x00\x00')
  s.cmd('available', b'U' + i)
  s.cmd('address', b'T' + i)
  s.cmd('read', b'u' + i + b(100))
  s.cmd('read more', b'u' + i + b(255))
  s.cmd('all read', b'U' + i)
  s.cmd('unknown id', b'U\xc8')
  s.cmd('begin unknown id', b'E\xc8' + port16(1) + b'127.0.0.1')
  s.cmd('broadcast', b'v' + i + port16(25561))
  u.close()


# Situations the original bridge does not survive. They are recorded as well,
# so that every difference to it is a decision and not an accident.
def crash(name, *payloads):
  def f(s, tmp):
    for p in payloads:
      s.cmd(text(p), p)
    s.cmd('works afterwards', b'Dk\xfev')
  f.__name__ = 'crash_' + name
  scenarios.append(f)

crash('unknown_command', b'?')
crash('empty_packet', b'')
crash('udp_close', b'e' + port16(25562) + b'127.0.0.1', b'q\x00')
crash('file_read_closed', b'G\x09\x05')
crash('file_write_closed', b'g\x09x')
crash('file_seek_closed', b's\x09\x00\x00\x00\x00')
crash('file_bad_mode', b'Fz/tmp/x')
crash('short_packet', b'r')

@scenario
def crash_write_to_ended_process(s, tmp):
  r = s.cmd('run', b'Rtrue')
  s.cmd('wait', b'W' + r[1:])
  s.cmd('write', b'I' + r[1:] + b'hello')
  s.cmd('works afterwards', b'Dk\xfev')

@scenario
def crash_read_from_write_only_file(s, tmp):
  r = s.cmd('open', b'Fw' + os.path.join(tmp, 'file').encode())
  s.cmd('read', b'G' + r[1:] + b(4))
  s.cmd('works afterwards', b'Dk\xfev')

@scenario
def crash_write_to_read_only_file(s, tmp):
  r = s.cmd('open', b'Fr/etc/passwd')
  s.cmd('write', b'g' + r[1:] + b'x')
  s.cmd('works afterwards', b'Dk\xfev')

@scenario
def crash_number_in_datastore(s, tmp):
  c = tcp(MAILBOX)
  c.sendall(b'{"command":"put","key":"n","value":5}')
  s.note('stored', read_json(c))
  s.cmd('get', b'dn')
  s.cmd('works afterwards', b'Dk\xfev')
  c.close()

@scenario
def crash_escaped_unicode(s, tmp):
  c = tcp(MAILBOX)
  c.sendall(b'{"command":"put","key":"u","value":"\\u00e4\\u20ac"}')
  s.note('stored', read_json(c))
  s.cmd('get', b'du')
  s.cmd('works afterwards', b'Dk\xfev')
  c.close()

@scenario
def crash_mailbox_object(s, tmp):
  c = tcp(MAILBOX)
  c.sendall(b'{"command":"raw","data":[1,{"a":null}]}{"command":"raw","data":null}')
  s.until('available', b'n', b'\x00\x00')
  s.cmd('read', b'm')
  s.cmd('read null', b'm')
  s.cmd('works afterwards', b'Dk\xfev')
  c.close()

@scenario
def crash_ssl_failed(s, tmp):
  # Nobody listens on this port
  s.cmd('connect', b'Z' + port16(1) + b'127.0.0.1')
  s.cmd('works afterwards', b'Dk\xfev')

@scenario
def crash_console_reset(s, tmp):
  c = tcp(CONSOLE)
  s.until('connected', b'a', b'\x00')
  c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
  c.close()
  time.sleep(0.5)
  s.cmd('connected afterwards', b'a')
  s.cmd('works afterwards', b'Dk\xfev')


def run(only):
  results = {}
  for f in scenarios:
    if only and f.__name__ not in only:
      continue
    log = []
    tmp = tempfile.mkdtemp()
    s = Sketch(log)
    try:
      f(s, tmp)
    except Exception as e:
      log.append(['<test aborted>', type(e).__name__ + ': ' + str(e)])
    if '-v' in sys.argv:
      print(f.__name__, s.stderr()[-1500:], file=sys.stderr)
    s.stop()
    shutil.rmtree(tmp, True)
    results[f.__name__] = log
    print('.', end='', file=sys.stderr)
    sys.stderr.flush()
  print(file=sys.stderr)
  return json.loads(json.dumps(results))


def main():
  global BRIDGE
  args = sys.argv[1:]
  if '--' in args:
    i = args.index('--')
    args, BRIDGE = args[:i], args[i + 1:]
  args = [a for a in args if a != '-v']
  mode = args[0]
  names = [a for a in args[1:] if a.endswith('.json')]
  only = [a for a in args[1:] if a not in names]
  results = run(only)
  if mode == 'record':
    with open(names[0], 'w') as f:
      f.write(json.dumps(results, indent=1, sort_keys=True, separators=(',', ': ')) + '\n')
    return 0
  expected = {}
  for name in names:
    with open(name) as f:
      expected.update(json.load(f))
  steps = failed = known = 0
  for scene in sorted(results):
    want, got = expected.get(scene, []), results[scene]
    for i in range(max(len(want), len(got))):
      steps += 1
      w = want[i] if i < len(want) else None
      g = got[i] if i < len(got) else None
      if w == g:
        continue
      if w and w[0] == KNOWN.get(scene):
        known += 1
      else:
        failed += 1
        print('%s:\n  expected %r\n  got      %r' % (scene, w, g))
  print('%d scenarios, %d steps, %d known differences, %d unexpected ones'
        % (len(results), steps, known, failed))
  return 1 if failed else 0


if __name__ == '__main__':
  sys.exit(main())
