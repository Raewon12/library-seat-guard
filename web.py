# =====================================================================
# web.py - 플라스크(Flask) 웹 서버
#
#  - 학생용 페이지(/)와 관리자 페이지(/admin)를 웹 브라우저에 보내 준다.
#  - 실시간 좌석 정보는 플라스크가 아니라, 브라우저의 자바스크립트가
#    MQTT(웹소켓 9001번 포트)로 mosquitto 브로커에 직접 접속해서 받는다.
#  - 반납 사진은 static/photos 폴더에 저장되며,
#    플라스크가 /static/photos/파일이름 주소로 자동 제공한다.
#
#  접속 주소: http://192.168.2.2:5000  (관리자: /admin)
# =====================================================================
from flask import Flask, render_template

app = Flask(__name__)


@app.route('/')
def student():
    """학생용 페이지: 좌석 상태, 온도, 습도, 밝기"""
    return render_template('student.html')


@app.route('/admin')
def admin():
    """관리자 페이지: 반납 사진, 강제 반납 버튼, 기준 시간 설정"""
    return render_template('admin.html')


if __name__ == '__main__':
    # 0.0.0.0 으로 열어야 같은 네트워크의 다른 컴퓨터(Mac)에서 접속할 수 있다
    app.run(host='0.0.0.0', port=5000)
