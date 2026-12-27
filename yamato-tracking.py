# -*- coding: utf-8 -*-
import ctypes
import io
import ssl
import sys
import threading
import winsound as ws

from PIL import Image, ImageEnhance
from bs4 import BeautifulSoup
from pystray import Icon, Menu, MenuItem
from requests.adapters import HTTPAdapter
from requests.packages.urllib3.poolmanager import PoolManager
from win11toast import notify
import darkdetect as dd
import requests
import schedule

from utils import resource_path

INTERVAL = 60
PreferredAppMode = {
    'Light': 0,
    'Dark': 1,
}
# https://github.com/moses-palmer/pystray/issues/130
ctypes.windll['uxtheme.dll'][135](PreferredAppMode[dd.theme()])


class YamatoAdapter(HTTPAdapter):
    def init_poolmanager(self, connections, maxsize, block=False):
        ctx = ssl.create_default_context()
        ctx.set_ciphers('@SECLEVEL=2:ECDH+AESGCM:ECDH+CHACHA20:ECDH+AES:DHE+AES:AESGCM:!aNULL:!eNULL:!aDSS:!SHA1:!AESCCM:!PSK')
        self.poolmanager = PoolManager(
            num_pools=connections,
            maxsize=maxsize,
            block=block,
            ssl_version=ssl.PROTOCOL_TLSv1_2,
            ssl_context=ctx,
        )


class taskTray:
    def __init__(self, codes):
        # 追跡番号と配達状態
        self.codes = dict()
        for code in codes:
            self.codes[code] = str()
        # 通知済みフラグ
        self.notified = False
        # スレッド実行モード
        self.stop_event = threading.Event()
        self.session = requests.Session()
        self.session.mount('https://', YamatoAdapter())

        # from favicon
        base = 'https://www.kuronekoyamato.co.jp'
        soup = BeautifulSoup(self.session.get(base).content, 'html.parser')
        href = soup.find('link', rel='apple-touch-icon-precomposed').get('href')
        self.icon_image = Image.open(io.BytesIO(self.session.get(base + href).content))
        self.dimm_image = ImageEnhance.Brightness(self.icon_image).enhance(0.5).convert('L')

        menu = Menu(
            MenuItem('Check', self.doCheck),
            MenuItem('Exit', self.stopApp),
        )
        self.app = Icon(name='PYTHON.win32.yamato', title='kuronekoyamato checker', icon=self.dimm_image, menu=menu)
        self.doCheck()

    def doCheck(self):
        lines = []
        count = 0
        icon = self.dimm_image

        for code in self.codes:
            url = 'https://toi.kuronekoyamato.co.jp/cgi-bin/tneko'
            with self.session.post(url, data={'number01': code}) as r:
                title = f'{code} 未登録'
                soup = BeautifulSoup(r.content, 'html.parser')
                st = soup.find('div', class_='tracking-invoice-block-detail')
                if st:
                    stat = st.find_all('li')[-1].find_all('div')
                    _stat = stat[0].text
                    _time = stat[1].text
                    _name = stat[2].text
                    title = f'{code} {_stat} {_time} {_name}'
                    if self.codes[code] != _stat:
                        self.codes[code] = _stat
                        print(title)
                        ws.PlaySound(resource_path('Assets/nc504967.wav'), ws.SND_FILENAME)

                    if _stat == '配達完了':
                        if self.notified is False:
                            self.notified = True
                            notify(
                                body=title,
                                audio='ms-winsoundevent:Notification.Reminder',
                            )
                        count = count + 1
                lines.append(title)

        if count:
            icon = self.icon_image

        self.app.title = '\n'.join(lines)
        self.app.icon = icon

    def runSchedule(self):
        schedule.every(INTERVAL).seconds.do(self.doCheck)

        while not self.stop_event.is_set():
            schedule.run_pending()
            if self.stop_event.wait(1):
                break

    def stopApp(self):
        self.stop_event.set()
        self.app.stop()

    def runApp(self):
        self.stop_event.clear()

        threading.Thread(target=self.doCheck).start()

        self.app.run()


if __name__ == '__main__':
    if len(sys.argv) > 1:
        codes = []
        for code in sys.argv[1:]:
            code = code.replace('-', '')
            if len(code) == 12 and str(int(code)) == code:
                codes.append(code)
        taskTray(codes).runApp()
    else:
        print(f'{sys.argv[0]} <tracking code ...>')
        exit(1)
