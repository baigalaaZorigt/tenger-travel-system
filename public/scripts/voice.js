// =====================================================
// «AI туслах»: микрофоноор асуулт хэлэх
// 1. 🎤 дарахад бичлэг эхэлнэ, дахин дарахад зогсоно.
// 2. Бичлэгийг Chimege-ийн шаарддаг WAV (16kHz, моно) болгоно.
// 3. Манай сервер рүү (/transcribe) илгээнэ. Сервер Chimege-ээр текст болгоно.
// 4. Ирсэн текстийг асуултын нүдэнд бичнэ. Хэрэглэгч шалгаад «Илгээх» дарна.
// =====================================================

(function () {
  const RATE = 16000;        // Chimege-д тохирох дууны давтамж
  const MAX_SECONDS = 60;    // Хамгийн урт бичлэг (3MB-аас хэтрэхгүй)
  const MIN_SECONDS = 0.5;   // Chimege: дор хаяж 0.5 секунд
  const MIN_SAMPLES = 26000; // Chimege: WAV файл дор хаяж 50KB (≈1.6 сек)

  const button = document.getElementById("mic");
  const status = document.getElementById("mic-status");
  const input = document.querySelector('.chat-form input[name="question"]');

  // Хуучин хөтөч эсвэл https биш хаяг дээр микрофон ажиллахгүй тул товчийг нуусан хэвээр үлдээнэ
  if (!button || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.AudioContext) return;
  button.hidden = false;

  let recording = null; // { stream, context, processor, chunks, timer }

  function showStatus(text, isError) {
    status.textContent = text || "";
    status.hidden = !text;
    status.classList.toggle("is-error", Boolean(isError));
  }

  function setRecording(on) {
    button.classList.toggle("is-recording", on);
    button.textContent = on ? "■" : "🎤";
    button.setAttribute("aria-label", on ? "Бичлэгийг зогсоох" : "Дуугаар асуух");
    button.title = button.getAttribute("aria-label");
  }

  async function start() {
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (error) {
      showStatus("Микрофон ашиглах зөвшөөрөл олгогдсонгүй. Хөтчийн тохиргооноос зөвшөөрнө үү.", true);
      return;
    }
    const context = new AudioContext();
    const source = context.createMediaStreamSource(stream);
    const processor = context.createScriptProcessor(4096, 1, 1);
    const chunks = [];
    processor.onaudioprocess = (event) => chunks.push(new Float32Array(event.inputBuffer.getChannelData(0)));
    source.connect(processor);
    processor.connect(context.destination);

    const timer = setTimeout(stop, MAX_SECONDS * 1000);
    recording = { stream, context, processor, chunks, timer };
    setRecording(true);
    showStatus("🔴 Сонсож байна… Ярьж дуусаад ■ товчийг дарна уу.");
  }

  async function stop() {
    if (!recording) return;
    const { stream, context, processor, chunks, timer } = recording;
    recording = null;
    clearTimeout(timer);
    processor.disconnect();
    stream.getTracks().forEach((track) => track.stop());
    const sampleRate = context.sampleRate;
    await context.close();
    setRecording(false);

    const samples = downsample(join(chunks), sampleRate, RATE);
    if (samples.length < RATE * MIN_SECONDS) {
      showStatus("Бичлэг хэт богино байна. Товчийг дараад асуултаа хэлнэ үү.", true);
      return;
    }
    await send(encodeWav(samples, RATE));
  }

  async function send(wav) {
    button.disabled = true;
    showStatus("⏳ Яриаг текст болгож байна…");
    try {
      const response = await fetch("/transcribe", {
        method: "POST",
        headers: { "Content-Type": "audio/wav" },
        body: wav,
      });
      const data = await response.json();
      if (!response.ok || !data.text) throw new Error(data.error || "Яриаг таньж чадсангүй.");
      input.value = input.value.trim() ? input.value.trim() + " " + data.text : data.text;
      input.focus();
      showStatus("✅ Текстийг шалгаад «Илгээх» дарна уу.");
    } catch (error) {
      showStatus(error.message || "Алдаа гарлаа. Дахин оролдоно уу.", true);
    } finally {
      button.disabled = false;
    }
  }

  // ---------- Дууны өгөгдөл боловсруулах ----------

  function join(chunks) {
    const result = new Float32Array(chunks.reduce((sum, c) => sum + c.length, 0));
    let offset = 0;
    for (const chunk of chunks) {
      result.set(chunk, offset);
      offset += chunk.length;
    }
    return result;
  }

  // Микрофоны давтамжийг (ихэвчлэн 44.1/48kHz) 16kHz болгож багасгана
  function downsample(samples, fromRate, toRate) {
    if (fromRate === toRate) return samples;
    const ratio = fromRate / toRate;
    const result = new Float32Array(Math.floor(samples.length / ratio));
    for (let i = 0; i < result.length; i++) {
      const start = Math.floor(i * ratio);
      const end = Math.min(Math.floor((i + 1) * ratio), samples.length);
      let sum = 0;
      for (let j = start; j < end; j++) sum += samples[j];
      result[i] = sum / Math.max(1, end - start);
    }
    return result;
  }

  // 16-bit PCM WAV файл үүсгэнэ. Chimege 50KB-аас бага WAV хүлээж авдаггүй тул
  // богино бичлэгийн ард чимээгүй хэсэг нэмж хэмжээг нь хүргэнэ.
  function encodeWav(samples, rate) {
    const count = Math.max(samples.length, MIN_SAMPLES);
    const buffer = new ArrayBuffer(44 + count * 2);
    const view = new DataView(buffer);
    const text = (offset, value) => [...value].forEach((ch, i) => view.setUint8(offset + i, ch.charCodeAt(0)));
    text(0, "RIFF"); view.setUint32(4, 36 + count * 2, true); text(8, "WAVE");
    text(12, "fmt "); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
    view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
    text(36, "data"); view.setUint32(40, count * 2, true);
    for (let i = 0; i < samples.length; i++) {
      const s = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    }
    return new Blob([buffer], { type: "audio/wav" });
  }

  button.addEventListener("click", () => (recording ? stop() : start()));
})();
