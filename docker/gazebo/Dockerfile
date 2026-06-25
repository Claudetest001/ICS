FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        gnupg \
        lsb-release \
    && install -m 0755 -d /etc/apt/keyrings \
    && curl -fsSL https://packages.osrfoundation.org/gazebo.gpg \
        -o /etc/apt/keyrings/gazebo.gpg \
    && chmod a+r /etc/apt/keyrings/gazebo.gpg \
    && . /etc/os-release \
    && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/gazebo.gpg] http://packages.osrfoundation.org/gazebo/ubuntu-stable ${VERSION_CODENAME} main" \
        > /etc/apt/sources.list.d/gazebo-stable.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends gz-harmonic \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
COPY sim/gazebo ./sim/gazebo

CMD ["gz", "sim", "-r", "-s", "sim/gazebo/worlds/ics_hotel.sdf"]
