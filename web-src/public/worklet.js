// SPDX-License-Identifier: Apache-2.0
// Próbki z mikrofonu do strony rozmowy, po ok. 2048 naraz.
class Capture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buffer = new Float32Array(2048);
    this.used = 0;
  }

  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (channel) {
      this.buffer.set(channel, this.used);
      this.used += channel.length;
      if (this.used + channel.length > this.buffer.length) {
        this.port.postMessage(this.buffer.slice(0, this.used));
        this.used = 0;
      }
    }
    return true;
  }
}

registerProcessor("talker-capture", Capture);
