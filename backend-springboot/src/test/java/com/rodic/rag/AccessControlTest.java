package com.rodic.rag;

import com.rodic.rag.config.AppProperties;
import com.rodic.rag.model.UserAccount;
import com.rodic.rag.security.AuthTokenService;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

class AccessControlTest {

    @Test
    void packageIsolationBlocksOtherPackageDocs() {
        UserAccount pkg1Eng = new UserAccount(3L, "eng_pkg1", "Engineer PKG-1", "engineer", List.of("PKG-1"));
        UserAccount pkg12Eng = new UserAccount(6L, "eng_pkg12", "Engineer PKG-1&2", "engineer", List.of("PKG-1", "PKG-2"));
        UserAccount ho = new UserAccount(2L, "ho_director", "Head Office", "head_office", List.of("all"));

        assertTrue(pkg1Eng.canAccessPackages(List.of("all")));
        assertTrue(pkg1Eng.canAccessPackages(List.of("PKG-1")));
        assertFalse(pkg1Eng.canAccessPackages(List.of("PKG-2")));
        assertFalse(pkg1Eng.canAccessPackages(List.of("PKG-3")));

        assertTrue(pkg12Eng.canAccessPackages(List.of("PKG-1", "PKG-2")));
        assertFalse(pkg12Eng.canAccessPackages(List.of("PKG-3")));

        assertTrue(ho.canAccessPackages(List.of("PKG-3")));
        assertTrue(ho.isPrivileged());
    }

    @Test
    void hmacTokenRejectsTampering() {
        AuthTokenService svc = new AuthTokenService(new AppProperties());
        String token = svc.signToken(Map.of("userId", 3, "username", "eng_pkg1", "role", "engineer"));
        assertNotNull(svc.verifyToken(token));

        String tampered = token.substring(0, token.length() - 2) + "xx";
        assertNull(svc.verifyToken(tampered));
    }
}
