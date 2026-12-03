#!/bin/sh
# entrypoint dos nós Hadoop: $1 = namenode | resourcemanager | worker
set -e
case "$1" in
  namenode)
    # formata só na primeira subida (o volume guarda os metadados)
    [ -d /hadoop/dfs/name/current ] || hdfs namenode -format -force -nonInteractive
    exec hdfs namenode ;;
  resourcemanager)
    exec yarn resourcemanager ;;
  worker)
    hdfs datanode &
    exec yarn nodemanager ;;
  *) exec "$@" ;;
esac
