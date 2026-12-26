##    This file is part of YunBridge.
##
##    YunBridge is free software; you can redistribute it and/or modify
##    it under the terms of the GNU General Public License as published by
##    the Free Software Foundation; either version 2 of the License, or
##    (at your option) any later version.
##
##    This program is distributed in the hope that it will be useful,
##    but WITHOUT ANY WARRANTY; without even the implied warranty of
##    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
##    GNU General Public License for more details.
##
##    You should have received a copy of the GNU General Public License
##    along with this program; if not, write to the Free Software
##    Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA
##
##    As a special exception, you may use this file as part of a free software
##    library without restriction.  Specifically, if other files instantiate
##    templates or use macros or inline functions from this file, or you compile
##    this file and link it with other files to produce an executable, this
##    file does not by itself cause the resulting executable to be covered by
##    the GNU General Public License.  This exception does not however
##    invalidate any other reasons why the executable file might be covered by
##    the GNU General Public License.
##
##    Copyright 2013 Arduino LLC (http://www.arduino.cc/)

from subprocess import Popen, PIPE

from fcntl import fcntl, F_SETFL
from os import O_NONBLOCK


class Processes:
  def __init__(self):
    self.processes = { }
    self.next_id = 0
    
  def create(self, cmd):
    # Start the background process
    try:
      proc = Popen(cmd, stdout=PIPE, stderr=PIPE, stdin=PIPE)
      fcntl(proc.stdout.fileno(), F_SETFL, O_NONBLOCK)
      fcntl(proc.stderr.fileno(), F_SETFL, O_NONBLOCK)
      proc.buffered_out = b''
      proc.buffered_err = b''
    except OSError as e:
      return None
    
    # Determine the next id to assign to process
    while self.next_id in self.processes:
      self.next_id = (self.next_id + 1) % 256
    self.processes[self.next_id] = proc
    return self.next_id
    
  def is_running(self, id):
    if id not in self.processes:
      return False
    proc = self.processes[id]
    if proc.poll() is None:
      return True
    else:
      return False
      
  def wait(self, id):
    if id not in self.processes:
      return None
    proc = self.processes[id]
    return proc.wait()
    
  def clean(self, id):
    if id not in self.processes:
      return
    proc = self.processes[id]
    if proc.poll() is None:
      try:
        proc.kill()
      except OSError:
        # Trap: [Errno 3] No such process
        pass
    del self.processes[id]
  
  def try_buffer_output(self, proc):
    if len(proc.buffered_out) < 32: 
      try:
        # read() returns None if there is no output yet
        proc.buffered_out += proc.stdout.read(32) or b''
      except IOError:
        # Traps: [Errno 11] Resource temporarily unavailable
        pass
      
  def read_output(self, id, maxlen):
    if id not in self.processes:
      return None
    proc = self.processes[id]
    self.try_buffer_output(proc)
    if len(proc.buffered_out) < maxlen:
      res = proc.buffered_out
      proc.buffered_out = b''
    else:
      res = proc.buffered_out[0:maxlen]
      proc.buffered_out = proc.buffered_out[maxlen:]
    return res

  def available_output(self, id):
    if id not in self.processes:
      return None
    proc = self.processes[id]
    self.try_buffer_output(proc)
    return len(proc.buffered_out)
               
  def write_input(self, id, data):
    if id not in self.processes:
      return
    proc = self.processes[id]
    try:
      proc.stdin.write(data)
      proc.stdin.flush()
    except IOError:
      # The process has ended
      pass
    
processes = Processes()

class RUN_Command:
  def __init__(self, processes):
    self.proc = processes

  def run(self, data):
    id = self.proc.create(data.split(b'\xFE'))
    if id is None:
      return bytes([1, 0])
    return bytes([0, id])

class RUNNING_Command:
  def __init__(self, processes):
    self.proc = processes
  
  def run(self, data):
    id = data[0]
    res = self.proc.is_running(id)
    if res:
      return b'\x01'
    else:
      return b'\x00'
      
class WAIT_Command:
  def __init__(self, processes):
    self.proc = processes
  
  def run(self, data):
    id = data[0]
    res = self.proc.wait(id)
    if res is None:
      res = 0
    return bytes([(res >> 8) & 0xFF, res & 0xFF])

class CLEAN_UP_Command:
  def __init__(self, processes):
    self.proc = processes
  
  def run(self, data):
    id = data[0]
    self.proc.clean(id)
    return b''

class READ_OUTPUT_Command:
  def __init__(self, processes):
    self.proc = processes
  
  def run(self, data):
    id = data[0]
    maxlen = data[1]
    res = self.proc.read_output(id, maxlen)
    if res is None:
      return b''
    return res

class AVAILABLE_OUTPUT_Command:
  def __init__(self, processes):
    self.proc = processes
  
  def run(self, data):
    id = data[0]
    avail = self.proc.available_output(id)
    if avail is None:
      avail = 0
    return bytes([avail])

class WRITE_INPUT_Command:
  def __init__(self, processes):
    self.proc = processes
  
  def run(self, data):
    id = data[0]
    data = data[1:]
    self.proc.write_input(id, data)
    return b''

def init(command_processor):
  command_processor.register(b'R', RUN_Command(processes))
  command_processor.register(b'r', RUNNING_Command(processes))
  command_processor.register(b'W', WAIT_Command(processes))
  command_processor.register(b'w', CLEAN_UP_Command(processes))
  command_processor.register(b'O', READ_OUTPUT_Command(processes))
  command_processor.register(b'o', AVAILABLE_OUTPUT_Command(processes))
  command_processor.register(b'I', WRITE_INPUT_Command(processes))
  
