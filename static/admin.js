// =================================================================
// admin.js - 관리자 페이지의 자바스크립트
//  - seat/status 토픽을 구독해 좌석 상태, 센서 값, 반납 사진을 보여 준다.
//  - [강제 반납], [저장] 버튼을 누르면 seat/cmd 토픽으로 명령을 보낸다.
//    라즈베리파이의 seat6.py 가 이 명령을 받아 처리한다.
// =================================================================

const client = new Paho.MQTT.Client(location.hostname, 9001, 'adm' + Math.random());
let filled = false;   // 시간 설정 칸을 처음 한 번만 현재 값으로 채우기 위한 표시

// seat/cmd 토픽으로 JSON 명령을 보낸다
function send(obj) {
  const m = new Paho.MQTT.Message(JSON.stringify(obj));
  m.destinationName = 'seat/cmd';
  client.send(m);
}

// 좌석 상태 메시지를 받을 때마다 화면 갱신
client.onMessageArrived = function (m) {
  const s = JSON.parse(m.payloadString);

  document.getElementById('state').textContent = s.state;
  document.getElementById('info').textContent =
    `거리 ${s.dist}cm · 온도 ${s.temp}°C · 습도 ${s.humi}% · 밝기 ${s.lux}lx · ` +
    `스탠드 ${s.stand ? 'ON' : 'OFF'}`;

  // 반납 사진이 있으면 보여 주고, 반납 대상인데 사진이 없으면 카메라 확인 안내
  document.getElementById('photoArea').innerHTML = s.photo
    ? `<b>반납 대상 사진</b><br><img src="${s.photo}">`
    : (s.state === 'RETURN' ? '반납 대상 (사진 없음 · 카메라 확인)' : '반납 사진 없음');

  // 처음 받은 메시지로 현재 기준 시간을 입력 칸에 채운다
  if (!filled) {
    document.getElementById('warn').value = s.warn;
    document.getElementById('retT').value = s.ret;
    document.getElementById('out').value  = s.out;
    filled = true;
  }
};

// [강제 반납] 버튼: 좌석을 빈 좌석으로 되돌리라는 명령
document.getElementById('ret').onclick = function () {
  send({ cmd: 'return' });
};

// [저장] 버튼: 입력한 기준 시간(초)을 보내는 명령
document.getElementById('save').onclick = function () {
  send({
    cmd: 'set',
    warn: +document.getElementById('warn').value,
    ret:  +document.getElementById('retT').value,
    out:  +document.getElementById('out').value,
  });
};

client.onConnectionLost = function () {
  document.getElementById('conn').textContent = 'MQTT 연결 끊김';
};

// 브로커 접속 후 seat/status 구독
client.connect({
  onSuccess: function () {
    document.getElementById('conn').textContent = 'MQTT 연결됨';
    client.subscribe('seat/status');
  },
  onFailure: function (e) {
    document.getElementById('conn').textContent = 'MQTT 연결 실패: ' + e.errorMessage;
  },
});
