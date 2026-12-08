package com.causalityflinger.agent;

/** Model pins shared by Agent and the isolated LiteRT inference service. */
enum GemmaModel {
    E2B("Gemma 4 E2B IT", "gemma-4-E2B-it-litert-lm", 2583085056L,
            "ab7838cdfc8f77e54d8ca45eadceb20452d9f01e4bfade03e5dce27911b27e42"),
    E4B("Gemma 4 E4B IT", "gemma-4-E4B-it-litert-lm", 3654467584L,
            "f335f2bfd1b758dc6476db16c0f41854bd6237e2658d604cbe566bcefd00a7bc");

    final String label, repository, sha256;
    final long bytes;

    GemmaModel(String label, String repository, long bytes, String sha256) {
        this.label = label;
        this.repository = "litert-community/" + repository;
        this.bytes = bytes;
        this.sha256 = sha256;
    }

    static GemmaModel find(String sha256) {
        for (GemmaModel model : values()) if (model.sha256.equals(sha256)) return model;
        return null;
    }
}
