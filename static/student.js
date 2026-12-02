// =================================================================
// student.js - 학생용 페이지의 자바스크립트
//  라즈베리파이의 mosquitto 브로커(웹소켓 9001번 포트)에 접속해
//  seat/status 토픽을 구독하고, 받은 좌석 정보를 화면에 표시한다.
// =================================================================

// 상태 코드 -> [화면에 보일 글자, 배경색]
const LABEL = {
  EMPTY:  ['빈 좌석',   '#2e8b57'],
  IN_USE: ['사용 중',   '#3d5a80'],
  OUT:    ['외출 중',   '#d4a017'],
  AWAY:   ['자리 비움', '#e07b00'],
  RETURN: ['반납 대상', '#c0392b'],
};

// 웹 페이지를 보내 준 서버(라즈베리파이) 주소로 MQTT 접속을 만든다.
// 클라이언트 ID는 겹치지 않도록 난수를 붙인다.
const client = new Paho.MQTT.Client(location.hostname, 9001, 'stu' + Math.random());

// seat/status 메시지(JSON)가 도착할 때마다 화면을 갱신한다
client.onMessageArrived = function (m) {
  const s = JSON.parse(m.payloadString);
  const [text, color] = LABEL[s.state] || [s.state, '#999'];

  // 좌석 상태: 외출 중이나 자리 비움이면 남은 초를 함께 보여 준다
  const badge = document.getElementById('badge');
  badge.textContent = text + (s.remain != null ? ` (${s.remain}초)` : '');
  badge.style.background = color;

  // 온도, 습도, 밝기
  document.getElementById('temp').textContent = s.temp + '°C';
  document.getElementById('humi').textContent = s.humi + '%';
  document.getElementById('lux').textContent  = s.lux + ' lx';
};

// 연결이 끊기면 알려 준다
client.onConnectionLost = function () {
  document.getElementById('conn').textContent = 'MQTT 연결 끊김';
};

// 브로커에 접속하고, 성공하면 seat/status 토픽을 구독한다
client.connect({
  onSuccess: function () {
    document.getElementById('conn').textContent = 'MQTT 연결됨';
    client.subscribe('seat/status');
  },
  onFailure: function (e) {
    document.getElementById('conn').textContent = 'MQTT 연결 실패: ' + e.errorMessage;
  },
});
