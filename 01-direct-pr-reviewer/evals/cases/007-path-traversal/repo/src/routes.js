const express = require("express");
const { readUpload } = require("./files");

const router = express.Router();

router.get("/uploads/:filename", (req, res) => {
  res.type("text/plain").send(readUpload(req.params.filename));
});

module.exports = router;
