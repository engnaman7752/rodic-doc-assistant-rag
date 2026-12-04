package com.rodic.rag.model;

import java.util.List;

public record UserAccount(
        long id,
        String username,
        String displayName,
        String role,
        List<String> packages
) {
    public boolean isPrivileged() {
        return "admin".equals(role) || "head_office".equals(role)
                || packages.stream().anyMatch(p -> "all".equalsIgnoreCase(p));
    }

    public boolean canAccessPackages(List<String> docPackages) {
        if (isPrivileged()) return true;
        if (docPackages == null || docPackages.isEmpty()) return false;
        if (docPackages.stream().anyMatch(p -> "all".equalsIgnoreCase(p))) return true;
        return docPackages.stream().anyMatch(dp ->
                packages.stream().anyMatch(up -> up.equalsIgnoreCase(dp))
        );
    }
}
