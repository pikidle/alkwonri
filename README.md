# 알권리

정치인·고위공직자의 공식 기록을 판단 없이 모아 보여 주는 앱 (창업 과제 시제품)

## 자동 갱신
- `.github/workflows/update.yml`이 매일 한국시간 새벽 3시 37분에 `scripts/update.py`를 실행함
- 갱신 항목: 국회의원 명단·정당·선거구·상임위, 법률안 발의·통과, 표결 참여율, 쟁점 법안, 공식 사진, 화면 기준일
- 수동 갱신 항목: 공약 문장, 선관위 재산·병역·전과·납세, 정치자금, 단체장·국무위원 정보
- 받아 온 자료가 비정상이면 파일을 바꾸지 않고 종료함

## 필요한 설정
- Settings > Secrets and variables > Actions > `ASSEMBLY_KEY` (열린국회정보 인증키)
- Settings > Pages > Branch: `main` / `(root)`

## 자료 출처
열린국회정보 Open API · 중앙선거관리위원회 · 공공데이터포털
