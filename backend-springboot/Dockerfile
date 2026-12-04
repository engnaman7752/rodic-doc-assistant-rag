FROM maven:3.9.9-eclipse-temurin-21 AS builder
WORKDIR /build
COPY backend-springboot/pom.xml ./pom.xml
RUN mvn dependency:go-offline -B
COPY backend-springboot/src ./src
RUN mvn clean package -DskipTests -B

FROM eclipse-temurin:21-jre
WORKDIR /app
COPY --from=builder /build/target/*.jar app.jar
EXPOSE 8080
ENTRYPOINT ["java", "-jar", "/app/app.jar"]
