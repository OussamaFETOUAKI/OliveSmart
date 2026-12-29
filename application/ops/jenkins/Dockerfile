FROM maven:3.9-eclipse-temurin-21 AS maven
FROM jenkins/jenkins:lts-jdk21
COPY --from=maven /usr/share/maven /opt/maven
ENV PATH="/opt/maven/bin:${PATH}"
RUN jenkins-plugin-cli --plugins workflow-aggregator junit
