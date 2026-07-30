# syntax=docker/dockerfile:1.7
FROM gradle:8.14-jdk17-alpine AS build
WORKDIR /workspace
COPY settings.gradle.kts build.gradle.kts gradle.properties ./
COPY src ./src
RUN --mount=type=cache,target=/home/gradle/.gradle \
    gradle --no-daemon clean test build

FROM alpine:3.22 AS datadog-java-agent
ARG DD_JAVA_AGENT_VERSION=1.50.0
RUN apk add --no-cache curl \
    && curl --fail --silent --show-error --location \
      "https://github.com/DataDog/dd-trace-java/releases/download/v${DD_JAVA_AGENT_VERSION}/dd-java-agent.jar" \
      --output /dd-java-agent.jar

FROM eclipse-temurin:17-jre-alpine
RUN apk add --no-cache curl \
    && addgroup -S app \
    && adduser -S -G app -u 10001 app
WORKDIR /app
COPY --from=build --chown=app:app /workspace/build/libs/hello-ecs-*.jar /app/app.jar
COPY --from=datadog-java-agent --chown=app:app /dd-java-agent.jar /opt/datadog/dd-java-agent.jar
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl --fail --silent http://127.0.0.1:8080/health || exit 1
ENTRYPOINT ["java", "-javaagent:/opt/datadog/dd-java-agent.jar", "-XX:MaxRAMPercentage=75.0", "-jar", "/app/app.jar"]
