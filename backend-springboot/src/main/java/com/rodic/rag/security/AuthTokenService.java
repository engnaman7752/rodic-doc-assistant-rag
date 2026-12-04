package com.rodic.rag.security;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.rodic.rag.config.AppProperties;
import org.springframework.stereotype.Service;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.Map;

@Service
public class AuthTokenService {
    private final AppProperties props;
    private final ObjectMapper mapper = new ObjectMapper();

    public AuthTokenService(AppProperties props) {
        this.props = props;
    }

    public String signToken(Map<String, Object> payload) {
        try {
            String json = mapper.writeValueAsString(payload);
            String data = Base64.getUrlEncoder().withoutPadding()
                    .encodeToString(json.getBytes(StandardCharsets.UTF_8));
            String sig = hmacSha256(data);
            return data + "." + sig;
        } catch (Exception e) {
            throw new IllegalStateException("Token signing failed", e);
        }
    }

    public Map<String, Object> verifyToken(String token) {
        if (token == null || !token.contains(".")) return null;
        String[] parts = token.split("\\.", 2);
        String expected = hmacSha256(parts[0]);
        if (!expected.equals(parts[1])) return null;
        try {
            byte[] decoded = Base64.getUrlDecoder().decode(parts[0]);
            return mapper.readValue(decoded, new TypeReference<>() {});
        } catch (Exception e) {
            return null;
        }
    }

    private String hmacSha256(String data) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            SecretKeySpec keySpec = new SecretKeySpec(
                    props.getAuthSecret().getBytes(StandardCharsets.UTF_8), "HmacSHA256"
            );
            mac.init(keySpec);
            byte[] raw = mac.doFinal(data.getBytes(StandardCharsets.UTF_8));
            return Base64.getUrlEncoder().withoutPadding().encodeToString(raw);
        } catch (Exception e) {
            throw new IllegalStateException("HMAC calculation failed", e);
        }
    }
}
