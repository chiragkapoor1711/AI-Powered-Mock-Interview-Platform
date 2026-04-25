let mediaRecorder;
let audioChunks = [];

function startRecording() {
  navigator.mediaDevices.getUserMedia({ audio: true })
    .then(stream => {
      mediaRecorder = new MediaRecorder(stream);
      mediaRecorder.start();
      console.log("🎙️ Recording started...");

      audioChunks = []; // clear previous chunks

      mediaRecorder.ondataavailable = e => {
        audioChunks.push(e.data);
      };

      mediaRecorder.onstop = () => {
        const audioBlob = new Blob(audioChunks, { type: 'audio/wav' });
        const formData = new FormData();
        formData.append('audio', audioBlob, 'user_input.wav');

        fetch('/process_audio', {
          method: 'POST',
          body: formData
        })
        .then(response => response.json())
        .then(data => {
          console.log("✅ Server replied:", data);

          if (data.transcript) {
            // Show user message
            document.getElementById("userMessages").innerHTML += `<p>You: ${data.transcript}</p>`;
          }

          if (data.ai_reply) {
            // Show AI reply
            document.getElementById("aiMessages").innerHTML += `<p>AI: ${data.ai_reply}</p>`;

            // Play AI voice reply
            const audio = new Audio(data.audio_url);
            audio.play();
          }

          if (data.error) {
            document.getElementById("userMessages").innerHTML += `<p style="color:red;">Error: ${data.error}</p>`;
          }
        });

        audioChunks = []; // reset chunks
      };

      // Stop recording after 5 seconds
      setTimeout(() => {
        mediaRecorder.stop();
        console.log("🛑 Recording stopped.");
      }, 5000);
    })
    .catch(error => {
      console.error("❌ Mic access denied:", error);
      alert("Mic permission denied. Please allow mic access to continue.");
    });
}
