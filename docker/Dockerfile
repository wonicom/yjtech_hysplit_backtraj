FROM ubuntu:20.04

# 기본 환경 설정
ENV DEBIAN_FRONTEND=noninteractive
ENV TZ=Asia/Seoul

RUN sed -i 's|http://.*.ubuntu.com|http://mirror.kakao.com/ubuntu|g' /etc/apt/sources.list

# 빌드 및 런타임 의존성 설치 + Python 3.10
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ gfortran libgfortran5 libquadmath0 \
    make wget unzip tar libpq-dev software-properties-common gnupg2 curl \
    && add-apt-repository ppa:deadsnakes/ppa -y --no-update \
    && apt-get update && apt-get install -y \
    python3.10 python3.10-dev python3.10-distutils python3.10-venv \
    && wget https://bootstrap.pypa.io/get-pip.py \
    && python3.10 get-pip.py \
    && rm get-pip.py \
    && rm -rf /var/lib/apt/lists/*

# python3.10, pip 기본 링크
RUN ln -s /usr/bin/python3.10 /usr/bin/python && ln -s /usr/bin/pip3 /usr/bin/pip

# HYSPLIT 실행파일 설치
WORKDIR /tmp
COPY docker/hysplit.v5.4.2_UbuntuOS20.04.6LTS_public.tar.gz .
RUN tar -xzf hysplit.v5.4.2_UbuntuOS20.04.6LTS_public.tar.gz && \
    mkdir -p /opt/hysplit/exec && \
    cp hysplit.v5.4.2_UbuntuOS20.04.6LTS_public/exec/* /opt/hysplit/exec/ && \
    chmod +x /opt/hysplit/exec/*

# 작업 디렉토리
WORKDIR /app

# Python 라이브러리 설치
COPY docker/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# FastAPI 코드 복사
COPY app ./app

# 데이터 볼륨 마운트 경로
VOLUME ["/data"]

# 포트 열기
EXPOSE 8000

# FastAPI 실행
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
