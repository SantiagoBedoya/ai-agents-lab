const fs = require("fs");
const path = require("path");

const UPLOAD_DIR = path.join(__dirname, "..", "uploads");

function listUploads() {
  return fs.readdirSync(UPLOAD_DIR);
}

function readUpload(filename) {
  const filePath = path.join(UPLOAD_DIR, filename);
  return fs.readFileSync(filePath, "utf8");
}

module.exports = { listUploads, readUpload };
