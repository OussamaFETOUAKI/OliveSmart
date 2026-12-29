FROM maven:3.9.9-eclipse-temurin-17 AS build
WORKDIR /build
COPY application/backend/ ./
ARG SERVICE
RUN mvn -B -ntp -pl ${SERVICE} -am package -DskipTests
RUN cp ${SERVICE}/target/${SERVICE}-1.0.0.jar /app.jar
FROM eclipse-temurin:17-jre
WORKDIR /app
RUN useradd --system --uid 10001 olive && chown olive /app
COPY --from=build /app.jar /app/app.jar
USER olive
ENTRYPOINT ["java", "-XX:MaxRAMPercentage=65", "-jar", "/app/app.jar"]
