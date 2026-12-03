# Imagem única dos nós Hadoop/YARN e do cliente Spark: o mesmo Python (3.11)
# precisa existir no driver e nos executores que rodam nos workers.
FROM apache/spark:3.5.6-python3 AS spark
FROM apache/hadoop:3.4.1 AS hadoop

FROM python:3.11-slim-bookworm
RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-17-jre-headless procps curl \
 && rm -rf /var/lib/apt/lists/*
ENV JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
COPY --from=hadoop /opt/hadoop /opt/hadoop
COPY --from=spark /opt/spark /opt/spark
ENV HADOOP_HOME=/opt/hadoop SPARK_HOME=/opt/spark HADOOP_CONF_DIR=/etc/hadoop-conf \
    PYSPARK_PYTHON=/usr/local/bin/python3 HDFS_NAMENODE_USER=root HDFS_DATANODE_USER=root \
    PYTHONPATH=/opt/spark/python:/opt/spark/python/lib/py4j-0.10.9.7-src.zip \
    PATH=/opt/hadoop/bin:/opt/spark/bin:$PATH
# Hadoop 3.4 em Java 17 precisa abrir módulos do java.base
ENV HADOOP_OPTS="--add-opens=java.base/java.lang=ALL-UNNAMED --add-opens=java.base/java.nio=ALL-UNNAMED --add-opens=java.base/sun.nio.ch=ALL-UNNAMED --add-opens=java.base/java.util=ALL-UNNAMED --add-opens=java.base/java.io=ALL-UNNAMED --add-opens=java.base/java.net=ALL-UNNAMED --add-opens=java.base/sun.security.action=ALL-UNNAMED"
COPY docker/spark-client/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --default-timeout=120 --retries=10 -r /tmp/requirements.txt
COPY docker/hadoop/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh && mkdir -p /hadoop/dfs /metastore /etc/hadoop-conf
WORKDIR /workspace
ENTRYPOINT ["/entrypoint.sh"]
CMD ["sleep", "infinity"]
