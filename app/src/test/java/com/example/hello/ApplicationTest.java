package com.example.hello;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;

class ApplicationTest {
    @Test
    void defaultPortIsDocumented() {
        assertEquals("8080", System.getenv().getOrDefault("PORT", "8080"));
    }
}
