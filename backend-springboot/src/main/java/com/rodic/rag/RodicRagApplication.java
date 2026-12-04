package com.rodic.rag;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableAsync;

@SpringBootApplication
@EnableAsync
public class RodicRagApplication {
    public static void main(String[] args) {
        SpringApplication.run(RodicRagApplication.class, args);
    }
}
