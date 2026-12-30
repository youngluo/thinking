/**
 * const add = (a: number, b: number, c: number) => a + b + c
 * const curriedAdd = curry(add)
 *
 * curriedAdd(1)(2)(3) // 6
 * curriedAdd(1, 2)(3) // 6
 * curriedAdd(1)(2, 3) // 6
 */
export default function curry<T extends (...args: any[]) => any>(func: T) {
  return function curried(...args: any[]): any {
    if (args.length < func.length) {
      return curried.bind(null, ...args)
    }
    return func(...args)
  }
}
