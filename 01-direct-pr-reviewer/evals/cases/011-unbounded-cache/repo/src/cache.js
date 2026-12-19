const cache = new Map();

function getValue(key, compute) {
  if (cache.has(key)) {
    return cache.get(key);
  }
  const value = compute(key);
  cache.set(key, value);
  return value;
}

function remember(key, value) {
  cache.set(key, value);
  return value;
}

module.exports = { getValue, remember };
